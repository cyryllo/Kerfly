"""
Layers panel (left side): one row per layer with colour, name, speed, passes,
power (M3 boards) and estimated time, in a frame with its column headers fixed
above the rows (docs/ui-mockups/PanelCombined); the material list and the
library button are its own widgets, placed by the window in the section's header.

Copyright (C) 2026 Kerfly contributors
Licensed under the GNU General Public License v3 or later. See LICENSE.
"""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractSpinBox, QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFrame,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QScrollArea,
                               QSizePolicy, QSpinBox, QToolButton, QVBoxLayout, QWidget)

from kerfly.core.layers import CUT, ENGRAVE, GCODE, RASTER
from kerfly.gui import icons, theme, widgets
from kerfly.gui.sizing import fit_spin
from kerfly.i18n import N_, _

KIND_NAMES = {RASTER: N_("Raster engrave"), ENGRAVE: N_("Vector engrave"), CUT: N_("Vector cut"),
              GCODE: N_("G-code")}


def _num_text(v):
    return ("%.4f" % v).rstrip("0").rstrip(".")


class ColorButton(QToolButton):
    def __init__(self, color, parent=None):
        super().__init__(parent)
        self.setFixedSize(theme.ICON_SMALL + 2, theme.ICON_SMALL + 2)
        widgets.set_role(self, "swatch")
        self.set_color(color)
        self.setToolTip(_("Layer colour; click to change"))

    def set_color(self, color):
        self.color = color
        self.setStyleSheet("QToolButton { background: %s; }" % color)      # the layer's colour (its frame: theme)


class _RowsArea(QScrollArea):
    """The layers' rows: as tall as all of them (its size hint: they use the panel's free room, the user's wish
    2026-12-02), down to PANEL_LAYER_ROWS_MIN when the panel is short; then they scroll inside it."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.hint_height = 0

    def sizeHint(self):
        return QSize(super().sizeHint().width(), self.hint_height)

    def minimumSizeHint(self):
        # as wide as its rows need (it never scrolls sideways); with more rows its scroll bar takes room from
        # the names' column, which stretches
        rows = self.widget().minimumSizeHint().width() if self.widget() is not None else 0
        return QSize(rows, self.minimumHeight())


ROW_MARGIN = 6          # above the first row and below the last one, inside the frame (the mockup's padding)


class LayersPanel(QWidget):
    """Signals: changed(layer) when a layer's settings change; structure_changed()
    when layers are added, removed, renamed or recoloured; material_chosen(index);
    manage_materials(); calc_raster()."""
    changed = Signal(object)
    structure_changed = Signal()
    material_chosen = Signal(int)
    manage_materials = Signal()
    add_layer = Signal(str)
    remove_layer = Signal(object)
    calc_raster = Signal()
    columns_changed = Signal()      # the columns got their widths: the panel may need to be wider

    def __init__(self, parent=None):
        super().__init__(parent)
        # (docs/ui-mockups/PanelCombined, Layers): a frame with the column headers (units in them) fixed on a
        # grey strip and the rows under them, scrolling inside the frame; then "+ Add layer" and the total
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(theme.SPACE_M)
        # the material and the library's button: shown in the section's header by the window
        self.material = QComboBox()
        self.material.setToolTip(_("Choose a material to set the speed, passes and power of all layers"))
        self.material.activated.connect(self._material_activated)
        self.material.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.material.setMinimumContentsLength(10)
        self.manage_button = widgets.icon_button("book", _("Material library: add, edit and delete materials"))
        self.manage_button.clicked.connect(self.manage_materials.emit)
        self.frame = QFrame()
        self.frame.setObjectName("panel_frame")
        fv = QVBoxLayout(self.frame)
        fv.setContentsMargins(1, 1, 1, 1)               # inside the frame's 1 px border
        fv.setSpacing(0)
        # the headers in a grid of their own (they do not scroll); its columns follow the rows' (_sync_columns)
        self.columns = QWidget()
        self.columns.setObjectName("layer_columns")
        self.columns.setAttribute(Qt.WA_StyledBackground, True)
        self.head_grid = QGridLayout(self.columns)
        self.head_grid.setContentsMargins(theme.SPACE_M, theme.SPACE_S, theme.SPACE_M, theme.SPACE_S)
        self.head_grid.setHorizontalSpacing(theme.SPACE_S)
        self.head_grid.setColumnStretch(1, 1)
        fv.addWidget(self.columns)
        self.grid_box = QWidget()
        self.grid = QGridLayout(self.grid_box)
        self.grid.setContentsMargins(theme.SPACE_M, ROW_MARGIN, theme.SPACE_M, ROW_MARGIN)
        self.grid.setHorizontalSpacing(theme.SPACE_S)
        self.grid.setVerticalSpacing(theme.SPACE_S)
        self.grid.setColumnStretch(1, 1)
        self.rows_area = _RowsArea()
        self.rows_area.setWidget(self.grid_box)
        self.rows_area.setWidgetResizable(True)
        self.rows_area.setFrameShape(QFrame.NoFrame)
        self.rows_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.rows_area.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        fv.addWidget(self.rows_area)
        self.rows_area.verticalScrollBar().rangeChanged.connect(lambda *_r: self._follow_scroll_bar())
        self.frame.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        v.addWidget(self.frame)
        bottom = QHBoxLayout()
        self.add_button = QToolButton()
        self.add_button.setIcon(icons.tabler("plus"))
        self.add_button.setIconSize(QSize(theme.ICON_SMALL, theme.ICON_SMALL))
        self.add_button.setText(_("Add layer"))
        self.add_button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.add_button.setFixedHeight(theme.HEIGHT_FIELD)
        self.add_button.setToolTip(_("Add a layer"))
        self.add_button.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(self.add_button)
        for kind in (CUT, ENGRAVE, RASTER):
            menu.addAction(_(KIND_NAMES[kind]), lambda k=kind: self.add_layer.emit(k))
        self.add_button.setMenu(menu)
        bottom.addWidget(self.add_button)
        bottom.addStretch(1)
        self.total_label = QLabel()
        bottom.addWidget(self.total_label)
        v.addLayout(bottom)
        self.rows = {}
        self.speed_unit = "mm/s"
        self.speed_factor = 1.0
        self.show_power = False

    # ---- materials --------------------------------------------------------
    def set_materials(self, names, current=-1):
        self.material.blockSignals(True)
        self.material.clear()
        self.material.addItem(_("(own settings)"))
        for n in names:
            self.material.addItem(n)
        self.material.setCurrentIndex(current + 1)
        self.material.blockSignals(False)

    def _material_activated(self, index):
        if index > 0:
            self.material_chosen.emit(index - 1)

    def clear_material(self):
        self.material.setCurrentIndex(0)

    # ---- rows ----------------------------------------------------------------
    def rebuild(self, layers, has_data, removable, speed_unit, show_power, gcode_file, speed_factor=1.0):
        """has_data(layer) -> bool; removable(layer) -> bool. speed_factor: shown speed = kept speed x it
        (mm/min of a GRBL machine)."""
        self.speed_unit = speed_unit
        self.speed_factor = float(speed_factor) or 1.0
        self.show_power = show_power
        for grid in (self.grid, self.head_grid):
            while grid.count():
                w = grid.takeAt(0).widget()
                if w is not None:
                    widgets.retire(w)          # hidden now, deleted by Qt later
            for col in range(grid.columnCount()):
                grid.setColumnMinimumWidth(col, 0)
        # the units are in the header, so the fields are narrow (the panel is about PANEL_WIDTH wide)
        headers = ["", _("Name"), _("Speed (%s)") % speed_unit, _("Passes"), _("Power (%)") if show_power else "",
                   _("Kerf (mm)"), _("Time"), ""]
        self.headers = {}
        for col, text in enumerate(headers):
            if text:
                # small, as in the mockup, and in two lines when longer than its column's fields (a long
                # header must not widen the panel: "Prędkość (mm/s)")
                self.headers[col] = widgets.label(text, "caption", wrap=True)
                self.headers[col].setProperty("panel_font", "small")
                # as wide as its column (set from the fields by _sync_columns), never wider: with room to
                # spare a wrapped label would take its own width and shift the columns after it
                self.headers[col].setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
                self.head_grid.addWidget(self.headers[col], 0, col)
        self.headers[6].setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.speed_header = self.headers[2]
        self.rows = {}
        row = 0
        for layer in layers:
            if layer.kind == GCODE and not gcode_file:
                continue
            if layer.kind != GCODE and gcode_file:
                continue
            data = has_data(layer)
            if not data and not removable(layer):
                continue                        # default layer with nothing on it: hide
            self._add_row(row, layer, data, removable(layer))
            row += 1
        self.columns.setVisible(row > 0)               # no layers: the hint alone, no empty columns
        if row == 0:
            hint = widgets.hint(_("Open a design to see its layers."), wrap=False)
            self.grid.addWidget(hint, 0, 0, 1, 8)
        self.row_count = max(1, row)
        self.add_button.setEnabled(not gcode_file)
        self._sync_columns()

    def _rows_height(self, rows):
        """The height of the rows' area showing this many rows (fields HEIGHT_FIELD tall, SPACE_S apart)."""
        rows = max(1, rows)
        return rows * theme.HEIGHT_FIELD + (rows - 1) * theme.SPACE_S + 2 * ROW_MARGIN

    def _sync_columns(self):
        """The headers' columns as wide as the rows' (two grids: the headers do not scroll); the rows' area
        as tall as all its rows, at least PANEL_LAYER_ROWS_MIN when the panel is short (then they scroll)."""
        # a column with nothing in it gets no spacing in a QGridLayout: an empty one in either grid (no box
        # in the headers, no kerf on any row, no delete button) would shift the columns after it, so every
        # column gets at least an empty placeholder in both grids (retired with the rows on a rebuild)
        for grid in (self.grid, self.head_grid):
            for col in range(8):
                if not any(grid.itemAtPosition(r, col) is not None for r in range(grid.rowCount())):
                    grid.addWidget(QWidget(), 0, col)

        def width(widget):
            if isinstance(widget, QLabel) and widget.wordWrap():
                return widget.minimumSizeHint().width()        # a header: its longest word, the rest wraps
            # a time cell is wider than its hint (room for "0:00:00"): the largest of hint and minimum
            return max(widget.sizeHint().width(), widget.minimumSizeHint().width(), widget.minimumWidth(), 0)
        for col in range(8):
            needed = 0
            for grid in (self.grid, self.head_grid):
                for r in range(grid.rowCount()):
                    item = grid.itemAtPosition(r, col)
                    if item is None or item.widget() is None:
                        continue
                    if grid.getItemPosition(grid.indexOf(item.widget()))[3] == 1:      # (not the hint row)
                        needed = max(needed, width(item.widget()))
            for grid in (self.grid, self.head_grid):
                grid.setColumnMinimumWidth(col, needed)
        n = self.row_count
        self.rows_area.hint_height = self._rows_height(n)
        self.rows_area.setMaximumHeight(self.rows_area.hint_height)
        self.rows_area.setMinimumHeight(self._rows_height(min(n, theme.PANEL_LAYER_ROWS_MIN)))
        self.rows_area.updateGeometry()
        self._follow_scroll_bar()
        self.columns_changed.emit()

    def _follow_scroll_bar(self):
        """With the rows' scroll bar shown, the headers end where the rows do (left of the bar)."""
        bar = self.rows_area.verticalScrollBar()
        room = bar.sizeHint().width() if bar.maximum() > 0 else 0      # (shown as soon as there is a range)
        self.head_grid.setContentsMargins(theme.SPACE_M, theme.SPACE_S, theme.SPACE_M + room, theme.SPACE_S)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._follow_scroll_bar()

    def _add_row(self, row, layer, has_data, removable):
        widgets = {}
        cb = QCheckBox()
        cb.setChecked(layer.enabled)
        cb.setToolTip(_("Include this layer in the job"))
        cb.toggled.connect(lambda on, l=layer: self._set(l, "enabled", on))
        self.grid.addWidget(cb, row, 0)
        name_box = QWidget()
        h = QHBoxLayout(name_box)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(theme.SPACE_S)
        color = ColorButton(layer.color)
        color.clicked.connect(lambda _c=False, l=layer, b=color: self._pick_color(l, b))
        h.addWidget(color)
        name = QLineEdit(layer.name)
        name.setFrame(False)
        name.setObjectName("layer_name")
        fm = name.fontMetrics()
        name.setMinimumWidth(fm.horizontalAdvance("Raster") + theme.SPACE_M)
        name.setToolTip(_("Layer name; click to rename"))
        name.editingFinished.connect(lambda l=layer, e=name: self._rename(l, e.text()))
        h.addWidget(name, 1)
        self.grid.addWidget(name_box, row, 1)
        if layer.kind != GCODE:
            f = self.speed_factor
            speed = QDoubleSpinBox()
            speed.setRange(0.1 * f, 10000 * f)
            speed.setDecimals(1 if f == 1 else 0)
            speed.setButtonSymbols(QAbstractSpinBox.NoButtons)      # typed in (the mockup); passes have arrows
            speed.setAlignment(Qt.AlignRight)
            speed.setValue(layer.speed * f)
            fit_spin(speed, 9999.9 * f)
            speed.setKeyboardTracking(False)
            speed.valueChanged.connect(lambda v, l=layer, f=f: self._set(l, "speed", v / f))
            self.grid.addWidget(speed, row, 2)
            widgets["speed"] = speed
        else:
            name.setToolTip(_("Paths from a G-code file; speeds come from the file (F words)"))
        passes = QSpinBox()
        passes.setRange(1, 100)
        passes.setSingleStep(1)
        passes.setButtonSymbols(QAbstractSpinBox.UpDownArrows)
        passes.setAlignment(Qt.AlignRight)
        passes.setValue(layer.passes)
        fit_spin(passes, 100)
        passes.setKeyboardTracking(False)
        passes.valueChanged.connect(lambda v, l=layer: self._set(l, "passes", v))
        self.grid.addWidget(passes, row, 3)
        if self.show_power:
            power = QDoubleSpinBox()
            power.setRange(0, 100)
            power.setDecimals(0)
            power.setButtonSymbols(QAbstractSpinBox.NoButtons)
            power.setAlignment(Qt.AlignRight)
            power.setValue(layer.power * 100.0)
            fit_spin(power, 100)
            power.setKeyboardTracking(False)
            power.valueChanged.connect(lambda v, l=layer: self._set(l, "power", v / 100.0))
            self.grid.addWidget(power, row, 4)
            widgets["power"] = power
        time_cell = QWidget()
        th = QHBoxLayout(time_cell)
        th.setContentsMargins(0, 0, 0, 0)
        th.setSpacing(0)
        th.addStretch(1)                                # right-aligned under its header
        time_label = QLabel("")
        th.addWidget(time_label)
        calc = None
        if layer.kind == RASTER:
            calc = QPushButton()
            calc.setIcon(icons.tabler("calculator"))
            calc.setIconSize(QSize(theme.ICON_SMALL, theme.ICON_SMALL))
            calc.setFixedSize(theme.HEIGHT_FIELD, theme.HEIGHT_FIELD)
            calc.setToolTip(_("Calculate raster time: prepare the raster now to estimate its engraving time"))
            calc.clicked.connect(self.calc_raster.emit)
            calc.hide()
            th.addWidget(calc)
        time_cell.setMinimumWidth(time_label.fontMetrics().horizontalAdvance("0:00:00") + theme.SPACE_M)
        if layer.kind == CUT:
            # kerf compensation: the width of the cut; outlines move out by half of it
            kerf = QDoubleSpinBox()
            kerf.setRange(0, 2)
            kerf.setDecimals(2)
            kerf.setSingleStep(0.05)
            kerf.setButtonSymbols(QAbstractSpinBox.NoButtons)
            kerf.setAlignment(Qt.AlignRight)
            kerf.setValue(layer.kerf)
            fit_spin(kerf, 1.99)
            kerf.setKeyboardTracking(False)
            kerf.setToolTip(_("Kerf: width of the laser's cut (measure it with Generators → Kerf test). The "
                              "outlines are cut half of it further out and the holes half of it further in, so "
                              "the parts come out at their drawn size. 0: off"))
            kerf.valueChanged.connect(lambda v, l=layer: self._set(l, "kerf", v))
            self.grid.addWidget(kerf, row, 5)
            widgets["kerf"] = kerf
        self.grid.addWidget(time_cell, row, 6)
        if removable:
            rm = QToolButton()
            rm.setIcon(icons.tabler("trash", theme.token("error")))
            rm.setIconSize(QSize(theme.ICON_SMALL, theme.ICON_SMALL))
            rm.setAutoRaise(True)
            rm.setToolTip(_("Delete this layer (its parts go back to the default layer)"))
            rm.clicked.connect(lambda _c=False, l=layer: self.remove_layer.emit(l))
            self.grid.addWidget(rm, row, 7)
        for w in (cb, name_box, passes):
            w.setEnabled(has_data or removable)
        self.rows[layer.id] = {"time": time_label, "calc": calc, **widgets}

    def set_times(self, times, format_time):
        """times: {layer.id: seconds or None}."""
        for layer_id, row in self.rows.items():
            t = times.get(layer_id, 0)
            unknown = layer_id in times and t is None
            row["time"].setText("" if unknown or layer_id not in times else format_time(t))
            row["time"].setVisible(not unknown)
            if row["calc"] is not None:
                row["calc"].setVisible(unknown)

    def set_speed(self, layer, speed):
        row = self.rows.get(layer.id)
        if row and "speed" in row:
            row["speed"].blockSignals(True)
            row["speed"].setValue(speed * getattr(self, "speed_factor", 1.0))
            row["speed"].blockSignals(False)

    # ---- edits ----------------------------------------------------------------
    def _set(self, layer, attr, value):
        setattr(layer, attr, value)
        if attr in ("speed", "passes", "power", "kerf"):
            self.clear_material()
        self.changed.emit(layer)

    def _rename(self, layer, text):
        text = text.strip()
        if text and text != layer.name:
            layer.name = text
            self.structure_changed.emit()

    def _pick_color(self, layer, button):
        c = QColorDialog.getColor(QColor(layer.color), self, _("Layer colour"))
        if c.isValid():
            layer.color = c.name()
            button.set_color(layer.color)
            self.structure_changed.emit()
