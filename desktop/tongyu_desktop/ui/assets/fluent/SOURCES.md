# Icon sources and provenance

This folder (`ui/assets/fluent/`) holds the official **Microsoft Fluent
System Icons** used by the Tongyu desktop client. It is the single icon source for the client:
every icon shipped with the client is vendored here, and no icon is loaded from any other
location.

## Upstream and licence

- Upstream project: Microsoft Fluent System Icons
- Repository: <https://github.com/microsoft/fluentui-system-icons>
- Licence: **MIT**, SPDX identifier `MIT`
  - Declared by the upstream repository (`LICENSE` file and npm package metadata). The npm
    registry record for `@fluentui/svg-icons@1.1.348` declares `"license": "MIT"`, and this
    matches the SPDX identifier derived from the retrieved licence text.
  - The verbatim licence text sits next to this file in
    [`LICENSE-Fluent-System-Icons.txt`](LICENSE-Fluent-System-Icons.txt).
- Copyright: Copyright (c) 2020 Microsoft Corporation

## Pinned version and retrieval

| Item | Value |
| --- | --- |
| npm package | `@fluentui/svg-icons` |
| Pinned version | `1.1.348` |
| Git reference used for raw file access | branch `main` |
| Retrieval date | 2026-12-15 |

## Vendoring edits

The icons were minimally edited during vendoring: the `width`/`height` attributes were removed
(leaving the `viewBox="0 0 24 24"` intact) and hard-coded `#212121` fills were rewritten to
`currentColor`; the SVG path geometry is unchanged.

## Variant policy

Only the **`regular` (outlined)** variants are vendored. The filled / `filled` variants were
deliberately **not** used — the client's visual language is outlined, and mixing variants would
make icons read inconsistently across themes.

## Adding an icon

Prefer the automated tool. It reproduces the vendoring edits below exactly, tries the canonical
raw GitHub URL first and falls back to the jsDelivr mirrors, and skips files that are already
vendored:

```sh
python tools/vendor_fluent_icons.py --check          # verify the set, no network
python tools/vendor_fluent_icons.py --only my_icon   # add one icon
python tools/vendor_fluent_icons.py --force          # refresh every file
```

Add the new stem to `STEM_TO_SOURCE` in `ui/icons.py`, then map a semantic name to it in the
`REGISTRY` map in the same file. Several stems intentionally share one upstream icon
(`book_open` and `library` are both the Book Open glyph), so a new call-site name usually needs
a registry entry rather than a new file.

To vendor by hand instead, follow this convention:

1. Fetch the icon from the upstream repository at the path:

   ```
   assets/<Folder Name With Spaces>/SVG/ic_fluent_<snake_case_name>_24_regular.svg
   ```

   For example, the "Arrow Download" folder name `Arrow Download` and the icon name
   `arrow_download` map to
   `assets/Arrow Download/SVG/ic_fluent_arrow_download_24_regular.svg`.

   Some names are not what you would guess: Fluent has no plain `compass` (use
   `compass_northwest`), no plain `task_list` (use `task_list_ltr`), and its trash can is named
   `delete`. Check `STEM_TO_SOURCE` in the vendor tool for the verified mapping.

2. Save it into this folder as `<asset_name>.svg`, using the snake_case name the vendored set
   already follows (for example `chevron_down.svg`, `arrow_clockwise.svg`). Which asset a call
   site asks for is declared by the `REGISTRY` map in `ui/icons.py`: a call site passes a
   semantic name such as `new` or `experts`, and `REGISTRY` maps it to the asset stem. An
   unmapped name raises `UnknownIcon`.

3. Drop the `width` and `height` attributes so the icon scales with the layout, keeping the
   `viewBox="0 0 24 24"` attribute exactly as published.

4. Rewrite every hard-coded fill colour (e.g. `#212121`) to `currentColor`.

5. **Never edit path data.** Path geometry, point order and precision stay byte-for-byte as
   upstream published them. If an icon looks wrong, re-vendor it; do not hand-tune the paths.

`curl` example (adapt the folder name, icon name and destination file name):

```sh
curl -fsSL \
  "https://raw.githubusercontent.com/microsoft/fluentui-system-icons/main/assets/Arrow%20Download/SVG/ic_fluent_arrow_download_24_regular.svg" \
  -o ui/assets/fluent/arrow_download.svg
```

Note that folder names containing spaces must be percent-encoded (`%20`) in the URL.

If `raw.githubusercontent.com` is unavailable, the same files are mirrored by jsDelivr using the
form `https://cdn.jsdelivr.net/gh/microsoft/fluentui-system-icons@main/<path>`, e.g.:

```sh
curl -fsSL \
  "https://cdn.jsdelivr.net/gh/microsoft/fluentui-system-icons@main/assets/Arrow%20Download/SVG/ic_fluent_arrow_download_24_regular.svg" \
  -o ui/assets/fluent/arrow_download.svg
```

After adding a file, apply the vendoring edits from steps 3–4. `tests/test_icon_set.py`
then proves the asset is a 24×24 outlined glyph that `QSvgRenderer` accepts, that every
registered name resolves to a real file, and that no call site uses an unregistered name.

## Exceptions: hand-tuned stylesheet assets

`chevron-down.svg`, `chevron-down-active.svg`, `chevron-up.svg`, `chevron-up-active.svg` and
`checkbox-check.svg` are **not** plain vendored copies. Qt resolves them by literal file name
from the stylesheet, and the chevrons are painted on a 16×16 canvas with the widget palette's
muted and active blues. The vendor tool never overwrites them; `--check` only confirms they
still exist. They are enumerated in `STYLESHEET_ASSETS` in `ui/icons.py`.

## Legacy assets

`legacy-superseded/` holds ten SVGs that no registry entry and no stylesheet reaches: eight
hand-drawn pre-unification Fluent lookalikes (`new`, `plus`, `refresh`, `discover`, `experts`,
`connectors`, `schedule`, `tool`) and two redundant hyphen-named duplicates (`edit`, `eye-off`).
They are kept for provenance only. **Do not copy this folder into a new project** — shipping
two assets for one concept is exactly how the icon language drifted apart before.

## Folder inventory

The directory listing is the source of truth for which icons are vendored. This document
intentionally does not enumerate them, so that adding an icon never requires editing this file.
