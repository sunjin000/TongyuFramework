"""Single icon entry point for the Tongyu desktop client.

Every functional icon in the shell, the pages and the popups resolves through
this module. The assets are vendored Microsoft Fluent System Icons,

  * **regular** (outlined) variants only -- never the ``filled`` ones,
  * 24px geometry drawn on a ``0 0 24 24`` viewBox,
  * monochrome, tinted per call site.

See ``assets/fluent/SOURCES.md`` for the upstream revision and the vendoring
convention, and ``assets/fluent/LICENSE-Fluent-System-Icons.txt`` for the
licence.

Three deliberate rules keep the set consistent:

1. Call sites pass a **semantic** name (``new``, ``experts``, ``send`` ...).
   :data:`REGISTRY` maps it to an asset file. An unknown name is a programming
   error, not a cosmetic fallback: it raises :class:`UnknownIcon`, so a typo
   fails loudly instead of painting some arbitrary glyph.
2. There is no stroke-weight knob. Fluent regular icons are outline *fills* --
   the line weight is part of the path data -- so a ``weight`` argument could
   only ever be a no-op that lies about what it does. Every glyph therefore
   carries Fluent's own designed optical weight.
3. ``assets/fluent`` is the only icon source. Nothing is loaded from a network
   URL, a font, a bitmap or a Unicode character.

Usage from any widget module::

    from ui.icons import svg_icon, line_icon

    button.setIcon(svg_icon('send', '#426E83', 20))
    button.setIcon(svg_icon('send', '#183D54', 20))   # active / hover state

``line_icon`` is a compatibility alias for call sites that still say "line
icon"; both return the same cached :class:`QIcon`.

Module API:

============================ ==================================================
:func:`svg_icon`             the one function most call sites need
:func:`line_icon`            alias of ``svg_icon``
:func:`resolve`              semantic name -> asset stem
:func:`asset_path`           semantic name -> absolute ``Path`` of the SVG
:func:`available`            every semantic name, sorted
:func:`vendored_stems`       every asset stem the registry reaches, sorted
:func:`stylesheet_search_path` value for ``QDir.setSearchPaths('tongyuicons', ...)``
:func:`set_asset_dir`        relocate the asset folder at runtime
:func:`load_all`             validate the whole set; returns failure strings
:data:`REGISTRY`             semantic name -> asset stem
:data:`STEM_TO_SOURCE`       asset stem -> upstream Fluent source path
:data:`STYLESHEET_ASSETS`    stems the QSS loads by literal file name
:class:`UnknownIcon`         raised for an unregistered name (a typo, not a fallback)
============================ ==================================================
"""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

#: Folder holding the vendored Fluent SVGs.
#:
#: Defaults to ``<this file>/assets/fluent`` so the module works no matter where
#: the package is copied. Call :func:`set_asset_dir` only when the new project
#: deliberately keeps the SVGs somewhere else; every public function reads this
#: at call time, so the override takes effect immediately.
ASSET_DIR: Path = Path(__file__).resolve().parent / 'assets' / 'fluent'


def set_asset_dir(path: str | Path) -> Path:
    """Point the loader at a different vendored-asset folder and return it.

    Clears the render cache, so an icon already drawn from the previous folder
    can never be handed back after the repoint.
    """
    global ASSET_DIR
    ASSET_DIR = Path(path).resolve()
    _ICON_CACHE.clear()
    return ASSET_DIR

#: Semantic name -> asset stem under :data:`ASSET_DIR`.
#:
#: Ordered by role so the single source of truth for the icon set stays
#: readable: shell/navigation, content types, roles, actions, state chrome.
REGISTRY: dict[str, str] = {
    # Shell and navigation
    'new': 'chat',
    'assistant': 'assistant',
    'experts': 'people_team',
    'schedule': 'calendar_clock',
    'schedule-add': 'calendar_add',
    'library': 'book_open',
    'discover': 'compass',
    'profile': 'person',
    'refresh': 'arrow_clockwise',
    'search': 'search',
    'filter': 'filter',
    'delete': 'delete',
    'close': 'dismiss',
    'chevron-down': 'chevron_down',
    'chevron-up': 'chevron_up',
    'chevron-right': 'chevron_right',
    'arrow-left': 'arrow_left',
    'arrow-right': 'arrow_right',
    'collapse': 'panel_left_contract',
    'expand': 'panel_left_expand',
    'notice': 'alert',

    # Content and knowledge types
    'research': 'document_search',
    'code': 'code',
    'edit': 'document_edit',
    'recent': 'history',
    'learn': 'lightbulb',
    'skill': 'wrench',
    'connector': 'plug_connected',
    'folder': 'folder',
    'paperclip': 'attach',
    'screenshot': 'image',
    'scissors': 'cut',
    'document': 'document',
    'book': 'library',
    'task-list': 'task_list',
    'database': 'database',
    'globe': 'globe',
    'link': 'link',
    'calendar': 'calendar',
    'clock': 'clock',
    'chart': 'chart_multiple',
    'send': 'send',
    'image': 'image',

    # Roles and privacy
    'team': 'people_team',
    'shield': 'shield_checkmark',
    'lock': 'lock_closed',
    'key': 'key',
    'person-add': 'person_add',
    'feedback': 'person_feedback',
    'sparkle': 'sparkle',

    # Actions
    'add': 'add',
    'connect': 'add',
    'copy': 'copy',
    'save': 'save',
    'upload': 'arrow_upload',
    'download': 'arrow_download',
    'settings': 'settings',
    'history': 'history',
    'open-folder': 'open_folder',
    'run': 'play',
    'stop': 'stop',
    'more': 'more_horizontal',
    'checkmark': 'checkmark',
    'checkbox-check': 'checkbox_check',
    'eye': 'eye',
    'eye-off': 'eye_off',
    'closed-eye': 'eye_off',
    'home': 'home',

    # Form and state chrome referenced by Qt stylesheets
    'alert-on': 'alert_on',
}

#: Asset stem -> (upstream folder name, upstream snake-case icon name).
#:
#: Used by ``tools/vendor_fluent_icons.py`` to re-fetch each asset. Several
#: stems deliberately share one upstream icon (``book_open`` and ``library``
#: are the same Book Open glyph, reached by two semantic names), so a new
#: call-site name usually needs a ``REGISTRY`` entry rather than a new file.
#: Folder names contain spaces; the vendor tool percent-encodes them.
STEM_TO_SOURCE: dict[str, tuple[str, str]] = {
    'add': ('Add', 'add'),
    'alert': ('Alert', 'alert'),
    'alert_on': ('Alert On', 'alert_on'),
    'arrow_clockwise': ('Arrow Clockwise', 'arrow_clockwise'),
    'arrow_download': ('Arrow Download', 'arrow_download'),
    'arrow_left': ('Arrow Left', 'arrow_left'),
    'arrow_right': ('Arrow Right', 'arrow_right'),
    'arrow_upload': ('Arrow Upload', 'arrow_upload'),
    'assistant': ('Chat', 'chat'),
    'attach': ('Attach', 'attach'),
    'book_open': ('Book Open', 'book_open'),
    'calendar': ('Calendar', 'calendar'),
    'calendar_add': ('Calendar Add', 'calendar_add'),
    'calendar_clock': ('Calendar Clock', 'calendar_clock'),
    'chart_multiple': ('Chart Multiple', 'chart_multiple'),
    'chat': ('Chat', 'chat'),
    'checkbox_check': ('Checkbox Checked', 'checkbox_checked'),
    'checkmark': ('Checkmark', 'checkmark'),
    'chevron_down': ('Chevron Down', 'chevron_down'),
    'chevron_right': ('Chevron Right', 'chevron_right'),
    'chevron_up': ('Chevron Up', 'chevron_up'),
    'clock': ('Clock', 'clock'),
    'code': ('Code', 'code'),
    'compass': ('Compass Northwest', 'compass_northwest'),
    'copy': ('Copy', 'copy'),
    'cut': ('Cut', 'cut'),
    'database': ('Database', 'database'),
    'delete': ('Delete', 'delete'),
    'dismiss': ('Dismiss', 'dismiss'),
    'document': ('Document', 'document'),
    'document_edit': ('Document Edit', 'document_edit'),
    'document_search': ('Document Search', 'document_search'),
    'eye': ('Eye', 'eye'),
    'eye_off': ('Eye Off', 'eye_off'),
    'filter': ('Filter', 'filter'),
    'folder': ('Folder', 'folder'),
    'globe': ('Globe', 'globe'),
    'history': ('History', 'history'),
    'home': ('Home', 'home'),
    'image': ('Image', 'image'),
    'key': ('Key', 'key'),
    'library': ('Book Open', 'book_open'),
    'lightbulb': ('Lightbulb', 'lightbulb'),
    'link': ('Link', 'link'),
    'lock_closed': ('Lock Closed', 'lock_closed'),
    'more_horizontal': ('More Horizontal', 'more_horizontal'),
    'open_folder': ('Folder Open', 'folder_open'),
    'panel_left_contract': ('Panel Left Contract', 'panel_left_contract'),
    'panel_left_expand': ('Panel Left Expand', 'panel_left_expand'),
    'people_team': ('People Team', 'people_team'),
    'person': ('Person', 'person'),
    'person_add': ('Person Add', 'person_add'),
    'person_feedback': ('Person Feedback', 'person_feedback'),
    'play': ('Play', 'play'),
    'plug_connected': ('Plug Connected', 'plug_connected'),
    'save': ('Save', 'save'),
    'search': ('Search', 'search'),
    'send': ('Send', 'send'),
    'settings': ('Settings', 'settings'),
    'shield_checkmark': ('Shield Checkmark', 'shield_checkmark'),
    'sparkle': ('Sparkle', 'sparkle'),
    'stop': ('Stop', 'stop'),
    'task_list': ('Task List LTR', 'task_list_ltr'),
    'wrench': ('Wrench', 'wrench'),
}

#: Asset stems Qt resolves by literal file name from the stylesheet, outside
#: this loader. They are painted on a 16x16 canvas with the widget palette's
#: muted and active blues, so they are hand-tuned rather than re-vendored;
#: ``tools/vendor_fluent_icons.py`` only checks that they still exist.
#:
#: A QSS reference such as ``image:url(tongyuicons:chevron-down.svg)`` is
#: resolved through the ``QDir.setSearchPaths('tongyuicons', [str(ASSET_DIR)])``
#: call in ``ui/styles.py``. ``chevron-down`` / ``chevron-up`` also exist as
#: 24px registry assets under the underscore names; the 16px files are the
#: stylesheet's own optical size and must not be replaced by the 24px ones.
STYLESHEET_ASSETS: tuple[str, ...] = (
    'chevron-down',
    'chevron-down-active',
    'chevron-up',
    'chevron-up-active',
    'checkbox-check',
)

#: Icon shown when ``STRICT_NAMES`` is disabled (diagnostic mode only).
FALLBACK = 'notice'

#: When true (the default), an unknown icon name raises :class:`UnknownIcon`.
#: Flip to false only while chasing a rendering problem, never in a release.
STRICT_NAMES = True


class UnknownIcon(KeyError):
    """Raised when an icon name has no entry in :data:`REGISTRY`."""

    def __init__(self, name: str):
        self.name = name
        near = sorted(
            candidate for candidate in REGISTRY if _similar(candidate, str(name))
        )[:5]
        hint = f' Closest known names: {", ".join(near)}.' if near else ''
        super().__init__(
            f'{name!r} is not a registered icon.{hint} '
            f'Add it to REGISTRY in ui/icons.py and vendor the Fluent '
            f'regular asset it points at.'
        )


def _similar(candidate: str, name: str) -> bool:
    head = name.strip().lower().lstrip('-')
    if not head:
        return False
    return head[:4] in candidate.lower() or candidate.lower()[:4] in head


_ICON_CACHE: dict[tuple[str, str, int], QIcon] = {}
_VIEWBOX = re.compile(r'viewBox="0 0 24 24"')
_ROOT_ATTRIBUTE_SIZE = re.compile(r'^(<svg\b[^>]*?)'
                                  r'\s+(?:width|height)="[^"]*"', re.MULTILINE)
_INK_ATTRIBUTE = re.compile(r'\b(fill|stroke)="(#[0-9a-fA-F]{3,8}|currentColor|none)"')
_HARD_CODED_COLOUR = re.compile(r'#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})\b')
_DRAWABLE = re.compile(r'<(path|circle|rect|ellipse|polyline|polygon|line)\b')

# Neutral inks baked into vendored sources; all are replaced during tinting.
_VENDORED_NEUTRALS = ('#212121', '#8DA6B5', '#000000', '#FFFFFF')


def resolve(name: str) -> str:
    """Resolve a call-site name to its asset stem.

    Raises :class:`UnknownIcon` for a name this module does not know, unless
    ``STRICT_NAMES`` has been turned off for diagnostics.
    """
    candidate = str(name)
    if candidate in REGISTRY:
        return REGISTRY[candidate]
    if STRICT_NAMES:
        raise UnknownIcon(candidate)
    return REGISTRY[FALLBACK]


def asset_path(name: str) -> Path:
    """Absolute path of the vendored SVG for ``name``."""
    return ASSET_DIR / f'{resolve(name)}.svg'


def stylesheet_search_path() -> list[str]:
    """Value to hand to ``QDir.setSearchPaths('tongyuicons', ...)``.

    The stylesheet can only load images by file name, so the module that owns
    the QSS must register this before applying the stylesheet::

        from PySide6.QtCore import QDir
        from .icons import stylesheet_search_path
        QDir.setSearchPaths('tongyuicons', stylesheet_search_path())
    """
    return [str(ASSET_DIR)]


def available() -> tuple[str, ...]:
    """Every semantic name this module can draw."""
    return tuple(sorted(REGISTRY))


def vendored_stems() -> tuple[str, ...]:
    """Every asset stem the registry reaches, sorted.

    Distinct from :func:`available`, which returns call-site names: several
    names share one stem (``library`` and ``book`` both draw ``library.svg``).
    """
    return tuple(sorted({resolve(name) for name in REGISTRY}))


def _tinted(source: str, colour: str) -> str:
    """Return ``source`` drawn in ``colour``.

    Vendored assets come in two shapes and both must tint correctly:

    * the upstream repository files carry a hard-coded ``fill="#212121"``,
    * the npm build strips the attribute entirely, so a re-exported path would
      otherwise fall back to SVG's initial fill (black) and ignore the theme.

    So the ink attribute is *replaced* when present and *injected* when the file
    has no explicit ink at all. ``fill="none"`` is always preserved, which is
    what keeps the outlined shapes reading as outlines.

    One residual case is handled deliberately narrowly: a path that still bakes
    in one of the neutrals the vendoring step used to leave behind
    (:data:`_VENDORED_NEUTRALS`) has that literal swapped for ``colour``. Any
    *other* hard-coded colour is left alone on purpose -- it is either a
    multi-colour brand glyph nobody should be recolouring, or an asset that
    skipped the vendoring step and needs ``tools/vendor_fluent_icons.py``.
    """
    source = _ROOT_ATTRIBUTE_SIZE.sub(r'\1', source)
    if not _DRAWABLE.search(source):
        return source

    def rewrite(match: re.Match[str]) -> str:
        attribute, value = match.group(1), match.group(2)
        if value == 'none':
            return match.group(0)
        return f'{attribute}="{colour}"'

    source = _INK_ATTRIBUTE.sub(rewrite, source)
    if _HARD_CODED_COLOUR.search(source):
        for neutral in _VENDORED_NEUTRALS:
            source = source.replace(neutral, colour)
    if 'fill="' not in source and 'stroke="' not in source:
        source = re.sub(r'^<svg', f'<svg fill="{colour}"', source, count=1)
    return source


def svg_icon(name: str, color: str = '#426E83', size: int = 24) -> QIcon:
    """Return the tinted, DPR-aware :class:`QIcon` for a semantic icon name.

    ``color`` replaces the monochrome ink of the vendored asset. ``size`` is
    the logical (device-independent) edge length; pixels are rendered at a
    scale factor so the glyph stays crisp on high-DPI screens.
    """
    stem = resolve(name)
    key = (stem, color, int(size))
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]

    scale = 4 if size <= 32 else max(2, (size + 31) // 32)
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(_source(stem, color).encode('utf-8'))
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(scale)

    icon = QIcon(pixmap)
    _ICON_CACHE[key] = icon
    return icon


def line_icon(kind: str, color: str = '#426E83', size: int = 24) -> QIcon:
    """Compatibility wrapper for controls that still say "line icon"."""
    return svg_icon(kind, color, size)


def rotated_svg_icon(name: str, color: str = '#426E83', size: int = 24, angle: float = 0.0) -> QIcon:
    """Render a Fluent SVG at high resolution, rotated before rasterization."""
    stem = resolve(name)
    scale = 4 if size <= 32 else max(2, (size + 31) // 32)
    box = int(size * 1.42) + 2
    pixmap = QPixmap(box * scale, box * scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(_source(stem, color).encode('utf-8'))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.translate(box * scale / 2.0, box * scale / 2.0)
    painter.rotate(float(angle))
    edge = size * scale
    renderer.render(painter, QRectF(-edge / 2.0, -edge / 2.0, edge, edge))
    painter.end()
    pixmap.setDevicePixelRatio(scale)
    return QIcon(pixmap)


def _source(stem: str, colour: str) -> str:
    if not ASSET_DIR.is_dir():
        raise UnknownIcon(
            f'asset folder does not exist: {ASSET_DIR}. Point the loader at the '
            f'vendored Fluent folder with ui.icons.set_asset_dir(), or restore '
            f'ui/assets/fluent/ next to ui/icons.py.'
        )
    path = ASSET_DIR / f'{stem}.svg'
    if not path.is_file():
        raise UnknownIcon(f'{stem}.svg (no vendored asset in {ASSET_DIR})')
    return _tinted(path.read_text(encoding='utf-8'), colour)


def load_all() -> list[str]:
    """Validate every registered icon; returns descriptions of the failures.

    Used by the icon-set test so a broken or missing vendored asset fails the
    suite instead of surfacing as an empty button in the running client. It
    exercises the real tint pipeline, not just the raw file, so a vendored
    source that renders black or renders nothing is caught too.
    """
    broken: list[str] = []
    for name in available():
        try:
            stem = resolve(name)
        except UnknownIcon as error:
            broken.append(f'{name}: unresolvable ({error})')
            continue
        path = ASSET_DIR / f'{stem}.svg'
        if not path.is_file():
            broken.append(f'{name} -> {stem}: missing file')
            continue
        try:
            source = path.read_text(encoding='utf-8')
            if not _VIEWBOX.search(source):
                broken.append(f'{name} -> {stem}: not a 24x24 viewBox asset')
            if not _DRAWABLE.search(source):
                broken.append(f'{name} -> {stem}: no drawable geometry')
            tinted = _tinted(source, '#426E83')
            if not QSvgRenderer(tinted.encode('utf-8')).isValid():
                broken.append(f'{name} -> {stem}: QSvgRenderer rejected it')
        except (OSError, ValueError) as error:  # pragma: no cover - diagnostics
            broken.append(f'{name} -> {stem}: {error}')
    return broken
