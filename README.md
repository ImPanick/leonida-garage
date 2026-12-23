# Leonida Garage

Offline vehicle collector: garages, model variants, loadouts, notes, comparisons, reviewed imports and backups. Original [MIT](LICENSE) code; no Rockstar assets or proprietary code are included.

**Install/load:** Python 3.11+ and a browser; no runtime packages needed.

```sh
git clone https://github.com/ImPanick/leonida-garage.git
cd leonida-garage
python3 -m leonida_garage --data-dir "$HOME/.local/share/leonida-garage" serve
```

Open the exact loopback URL printed in the terminal. Keep the terminal open; **Ctrl+C** stops the server. Restart with the same data folder. Existing schema 1 data needs the [documented migration](docs/INSTALLATION.md).

**Controls:** mouse/touch or **Tab**, **Shift+Tab**, **Enter** and **Space** on standard browser controls. Use **Add vehicle**, **Save vehicle**, search/filters, garage/catalog forms, **Compare configurations**, **Review changes**, history recovery, **Export JSON**, import preview and **Create verified backup**. CLI: `python3 -m leonida_garage --help`.

**Uninstall:** stop the server and remove the cloned folder. Separate collection data is retained; delete that folder only to erase your collection.

**Status:** standalone/offline prototype, not a playable game release. Ownership/allocations are manual claims. No in-game loader or bindings; native GTA VI compatibility is unproven. Linux/Python 3.12/Chromium have local runtime evidence; other platforms need validation.

[User guide](docs/USER_GUIDE.md) · [Features](docs/FEATURES.md) · [Configuration](docs/CONFIGURATION.md) · [Compatibility/checks](docs/COMPATIBILITY.md) · [Adapter contract](docs/ADAPTER_CONTRACT.md)
