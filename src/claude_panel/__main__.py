import sys

if "--key-helper" in sys.argv[1:]:  # the packaged app as the CLI's apiKeyHelper: no Qt, see keyhelper.py
    from claude_panel.keyhelper import main as key_helper

    sys.exit(key_helper(sys.argv[sys.argv.index("--key-helper") + 1 :]))

from claude_panel.app import main  # noqa: E402

main()
