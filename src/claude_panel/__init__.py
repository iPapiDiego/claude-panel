"""Claude chat window for the KDE Plasma 6 top panel and the macOS menu bar."""

import sys

if sys.version_info >= (3, 15):
    import concurrent.futures
    from concurrent.futures.thread import ThreadPoolExecutor

    concurrent.futures.ThreadPoolExecutor = ThreadPoolExecutor
