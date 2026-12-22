# Installation, update and removal

Use Python 3.11+ and a current browser. The normal source-folder installation is entirely offline and requires no package installer or downloaded dependency.

1. Extract the public source archive into its own folder. Keep the source folder separate from vehicle data.
2. Open a terminal in that folder. Check `python3 --version` (`python` may be the command on Windows).
3. Start `python3 -m leonida_garage --data-dir /path/to/my-garage serve`. Choose a writable local folder dedicated to Garage. The app creates it if needed. A relative path is relative to the terminal's current folder.
4. Open the exact `http://127.0.0.1:PORT/#token=…` URL printed in the terminal. Keep that terminal running. The token is specific to this server session and is removed from the address bar after the UI loads. Refresh works in the same tab through session storage. A fresh tab needs the startup URL again.
5. Stop with Ctrl+C. Restart with the same data directory to keep the same collection. Use `status` in place of `serve` to check integrity.

There is no bundled launcher, global input hook, game loader or native mod installer. Port binding is fixed to loopback. Do not expose the server through a public proxy. The server is for one local trusted user; filesystem access permits reading its unencrypted database and backups.

The optional standard Python package path uses the included `pyproject.toml`. If setuptools 68+ is already available in your environment, `python3 -m pip install --no-deps --no-build-isolation .` installs the module and `leonida-garage` command. This optional build path needs build tooling; source-folder use remains dependency-free. Python packaging uses explicit package and static-file allowlists and excludes development documents.

## Update

Create a verified backup and JSON export, stop the server, and extract the new source into a separate new folder. Start it with the same explicit data directory. Unsupported database schema versions are refused without reset. This release uses schema 1 and performs no schema migration. Keep the previous source and backup until you have inspected the updated collection. Do not merge different data folders by copying SQLite files over one another; use import preview.

## Remove

Stop the server. Remove only the extracted source folder (or use `python3 -m pip uninstall leonida-garage` for a standard package installation). The source-folder installation owns exactly the extracted source files and creates no system services or registry entries. A standard Python installation has its usual distribution `RECORD` receipt. Both methods retain the separate data directory. Delete that directory and separately copied exports/backups only if you intend to remove your personal collection.

The project has no external service or mandatory integration to disconnect. Keep data out of the source folder so replacing/removing source cannot remove your collection.
