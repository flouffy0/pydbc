"""Reference pyprove adapters (lazy, isolated from the core/runtime).

Nothing in this package is imported by `import pyprove`; each module is loaded
only when its `pyprove-adapter-*` entry point is executed or a caller imports it
explicitly. Adapter modules depend only on the Python standard library and
spawn external backend executables that the user configures.
"""
