"""What happens when the user works with the keys of Ajustes > Proveedor: test, save, use, forget.

The window owns the chat and does the switch (`activate`); this only walks the user's steps:
  «Guardar y probar»: the key is tested (core/key_check.py, one token to the provider) and, only if it works, it goes
  to the system keychain (system/secrets.py); then a dialog says what that provider does not support and where the
  data goes, and only if the user accepts the provider is activated.
  «Usar este proveedor»: the keychain is asked whether the key is there, the same dialog is shown again (a provider with
  a key is never activated without it) and, if the user accepts, the provider is activated.
  «Borrar key»: it leaves the keychain; if that provider was the active one the window goes back to Claude.
GPT also needs the Codex CLI the user installs (system/codex_cli.py): without it, or with an old one, it is not
activated and «Volver a comprobar» looks again.
EVERY call to the keychain runs in a thread: a locked KWallet can wait for the user for as long as it wants and the
window must not freeze. The key typed travels no further than the thread that tests and saves it; the chat never
gets it (the CLI asks the keychain itself through the key helper: claude_panel/keyhelper.py).
"""

import threading
from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from claude_panel.core import providers
from claude_panel.system import secrets
from claude_panel.ui.components import limitations_dialog
from claude_panel.ui.components.provider_section import ProviderSection


def _codex_problem() -> str:
    """system/codex_cli.py is only imported when GPT is going to be used: not at the start of the app."""
    from claude_panel.system import codex_cli

    return codex_cli.problem()


def _check_key(provider: providers.Provider, key: str):
    """core/key_check.py (urllib) is only imported when a key is going to be tested: not at the start of the app."""
    from claude_panel.core import key_check

    return key_check.check_key(provider, key)


class ProviderFlow(QObject):
    _done = Signal(object, object)  # (what to do, its argument): from a thread, queued to the UI thread
    key_known = Signal(str, object, str)  # provider id, whether its key is in the keychain (None: unknown), problem

    def __init__(
        self,
        section: ProviderSection,
        activate: Callable[[str], None],
        check: Callable = _check_key,
        store=secrets,
        confirm: Callable = limitations_dialog.confirm,
        codex_problem: Callable[[], str] = _codex_problem,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.section = section
        self._activate = activate  # (provider id): the window switches to it
        self._check = check
        self._store = store
        self._confirm = confirm  # (provider, parent widget) -> True if the user accepts
        self._codex_problem = codex_problem  # () -> why GPT cannot run here, or «»; it blocks
        self._attempt = 0  # the result of an older attempt is ignored
        self._looking = False  # one look at the keychain at a time (a locked one must not pile threads)
        self._next_look: providers.Provider | None = None  # the last provider asked while that one was running
        section.save_requested.connect(self._save)
        section.activate_requested.connect(self._use)
        section.delete_key_requested.connect(self._delete)
        section.selected_changed.connect(self.refresh)
        self._done.connect(lambda then, result: then(result))

    def _background(self, work: Callable, then: Callable) -> None:
        """`work()` in a thread, `then(its result)` in the UI thread. `work` must not raise."""
        threading.Thread(target=lambda: self._done.emit(then, work()), daemon=True).start()

    # ------------------------------------------------------------ asking the keychain
    def _look(self, provider: providers.Provider) -> tuple:
        """(provider id, keychain available, key present or None if unknown, problem); in a thread."""
        try:
            available = self._store.available()
            has_key = None
            if available and provider.uses_key:
                has_key = self._store.get_key(provider.id) is not None
            problem = "" if available or not provider.uses_key else secrets.NO_KEYCHAIN
            return provider.id, available, has_key, problem
        except secrets.SecretsError as error:
            return provider.id, False, None, str(error)
        except Exception:  # noqa: BLE001 - nothing a keychain does may take the window down
            return provider.id, False, None, secrets.NO_KEYCHAIN

    def refresh(self, provider_id: str | None = None) -> None:
        """Ask the keychain whether the provider has a key (the shown one by default). Answers `key_known`.

        One answer at a time: switching providers quickly (or opening Ajustes while a locked keychain is answering)
        would otherwise leave a thread per switch waiting for the same lock. The last provider asked is the one
        looked at when the thread in flight ends.
        """
        provider = providers.get(provider_id or self.section.selected())
        if not provider.uses_key:  # the subscription needs no keychain: do not touch it (it can block)
            self.key_known.emit(provider.id, True, "")
            return
        if self._looking:
            self._next_look = provider
            return
        self._start_look(provider)

    def _start_look(self, provider: providers.Provider) -> None:
        self._looking = True
        self._background(lambda: self._look(provider), self._looked)

    def _looked(self, result: tuple) -> None:
        self._looking = False
        provider_id, available, has_key, problem = result
        self.section.set_keychain(available)
        if has_key is not None:
            self.section.set_key_state(provider_id, has_key)
        if problem and provider_id == self.section.selected():
            self.section.show_message(problem, ok=False)
        uses_key = providers.get(provider_id).uses_key
        self.key_known.emit(provider_id, has_key if uses_key else True, problem)
        pending, self._next_look = self._next_look, None
        if pending is not None and pending.id != provider_id:  # the user moved on while it was answering
            self._start_look(pending)

    def _engine_problem(self, provider: providers.Provider) -> str:
        """Why the program that runs this provider is not usable, or «»; in a thread (asking Codex its version
        starts Node)."""
        if provider.engine != providers.CODEX_ENGINE:
            return ""
        try:
            return self._codex_problem()
        except Exception:  # noqa: BLE001 - whatever happens, the section must stop waiting
            return "No pude comprobar Codex."

    # ------------------------------------------------------------ the steps
    def _save(self, provider_id: str, key: str) -> None:
        provider = providers.get(provider_id)
        self._attempt += 1
        attempt = self._attempt
        self.section.set_busy(True)
        self.section.show_message(f"Probando la key con {provider.name}…")

        def work():
            try:
                result = self._check(provider, key)
            except Exception:  # noqa: BLE001 - whatever happens, the section must stop waiting
                from claude_panel.core import key_check

                result = key_check.KeyCheck(False, f"No pude probar la key con {provider.name}.")
            error = ""
            if result.ok:  # saved here too: the keychain can block
                try:
                    self._store.set_key(provider_id, key)
                except secrets.SecretsError as problem:
                    error = str(problem)
                except Exception:  # noqa: BLE001
                    error = secrets.NO_KEYCHAIN
            missing = self._engine_problem(provider) if result.ok and not error else ""
            return attempt, provider_id, result, error, missing

        self._background(work, self._saved)

    def _saved(self, outcome: tuple) -> None:
        attempt, provider_id, result, error, missing = outcome
        if attempt != self._attempt:
            return
        self.section.set_busy(False)
        provider = providers.get(provider_id)
        selected = provider_id == self.section.selected()
        if provider.engine == providers.CODEX_ENGINE and not selected:
            if result.ok and not error:
                self.section.set_key_state(provider_id, True)
                self.key_known.emit(provider_id, True, "")
            return
        if not result.ok:
            self.section.show_message(result.message, ok=False)
            return
        if error:  # no keychain: the key is NOT kept anywhere
            self.section.show_message(error, ok=False)
            return
        self.section.clear_key_field()
        self.section.set_key_state(provider_id, True)
        self.key_known.emit(provider_id, True, "")
        if not selected:  # the user moved on: a result never switches to another provider
            self.section.show_message(f"Key de {provider.name} guardada en el llavero. No se activó.", ok=None)
            return
        if missing:
            self.section.show_message(f"Key guardada en el llavero. {missing}", ok=False, retry=True)
            return
        if not self._confirm(provider, self.section.window()):
            # The key stays in the keychain (nothing is deleted); «Usar» shows these limits again before activating.
            self.section.show_message(f"Key guardada en el llavero. {provider.name} no se activó.", ok=None)
            return
        self.section.show_message(result.message, ok=True)
        self._activate(provider_id)

    def _use(self, provider_id: str) -> None:
        provider = providers.get(provider_id)
        if not provider.uses_key:
            if not provider.chatgpt_login:
                self._activate(provider_id)
            elif not self.section.busy:
                self.section.set_busy(True)
                self.section.show_message("Comprobando Codex…")
                self._background(lambda: self._engine_problem(provider), self._used_chatgpt)
            return
        if provider.engine == providers.CODEX_ENGINE:
            if self.section.busy:
                return
            self.section.set_busy(True)
            self.section.show_message("Comprobando Codex…")
        self._background(lambda: (self._look(provider), self._engine_problem(provider)), self._used)

    def _used_chatgpt(self, missing: str) -> None:
        self.section.set_busy(False)
        if self.section.selected() != providers.GPT.id:
            return
        self.section.show_message("")
        if missing:
            self.section.show_message(missing, ok=False, retry=True)
        elif self._confirm(providers.GPT, self.section.window()):
            self._activate(providers.GPT.id)
        else:
            self.section.show_message("GPT (ChatGPT) no se activó.")

    def _used(self, outcome: tuple) -> None:
        (provider_id, available, has_key, problem), missing = outcome
        provider = providers.get(provider_id)
        if provider.engine == providers.CODEX_ENGINE:
            self.section.set_busy(False)
            if provider_id != self.section.selected():
                return
            self.section.show_message("")
        if problem or not available:
            self.section.set_keychain(available)
            self.section.show_message(problem or secrets.NO_KEYCHAIN, ok=False)
        elif not has_key:
            self.section.set_key_state(provider_id, False)
            self.section.show_message(f"Falta la key de {provider.name}.", ok=False)
        elif provider_id != self.section.selected():  # the user picked another one while the keychain answered
            return
        elif missing:
            self.section.show_message(missing, ok=False, retry=True)
        elif self._confirm(provider, self.section.window()):  # never activated without seeing what it does not do
            self._activate(provider_id)
        else:
            self.section.show_message(f"{provider.name} no se activó.", ok=None)

    def _delete(self, provider_id: str) -> None:
        def work():
            try:
                self._store.delete_key(provider_id)
                return provider_id, ""
            except secrets.SecretsError as error:
                return provider_id, str(error)
            except Exception:  # noqa: BLE001
                return provider_id, secrets.NO_KEYCHAIN

        self._background(work, self._deleted)

    def _deleted(self, outcome: tuple) -> None:
        provider_id, error = outcome
        show_result = provider_id != providers.GPT_API.id or provider_id == self.section.selected()
        if error:
            if show_result:
                self.section.show_message(error, ok=False)
            return
        self.section.set_key_state(provider_id, False)
        if show_result:
            self.section.show_message("Key borrada del llavero.", ok=True)
        self.key_known.emit(provider_id, False, "")
        if self.section.active == provider_id:  # nothing to talk with: back to the subscription
            self._activate(providers.CLAUDE.id)
