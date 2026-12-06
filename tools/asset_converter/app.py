from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, QStandardPaths, Qt, QThread, QUrl, Signal
from PySide6.QtGui import (
    QColor, QDesktopServices, QFont, QFontDatabase, QIcon, QKeySequence,
    QPainter, QPen, QShortcut, QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QSizePolicy, QSpinBox, QStackedWidget, QVBoxLayout, QWidget,
)

from .conversion import (
    APP_DIR, COLOR_FORMATS, FONTS, IMAGE_SUFFIXES, clean_symbols, convert_font,
    convert_image, font_identifier, image_exports, image_identifier, output_filename,
)
from .font_import import read_font_c
from .theme import STYLES, image_artwork


def label(text="", name="") -> QLabel:
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(name)
    return widget


def card():
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 14, 18, 14)
    layout.setSpacing(9)
    return frame, layout


class ChoiceBox(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#547162"), 1.5))
        x, y = self.width() - 15, self.height() // 2
        painter.drawLine(x - 4, y - 2, x, y + 2)
        painter.drawLine(x, y + 2, x + 4, y - 2)
        painter.end()


class FontPreview(QLabel):
    def set_sample(self, text):
        self.full_text = text
        self._fit_text()

    def _fit_text(self):
        width = max(0, self.width() - 20)
        self.setText(self.fontMetrics().elidedText(self.full_text, Qt.TextElideMode.ElideRight, width))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "full_text"):
            self._fit_text()


class ConversionJob(QThread):
    progress = Signal(int)
    report = Signal(list, list, list)
    image_started = Signal(int)
    image_finished = Signal(int, str)

    def __init__(self, image_outputs, color, font_options, parent):
        super().__init__(parent)
        self.image_outputs = image_outputs
        self.color = color
        self.font_options = font_options

    def run(self):
        outputs, errors, notes = [], [], []
        if self.font_options:
            try:
                font, size, symbols, destination, identifier = self.font_options
                summary = convert_font(font, size, symbols, destination, identifier)
                outputs.append(destination)
                missing = summary["missing"]
                if missing:
                    sample = "、".join(f"{char} (U+{ord(char):04X})" for char in missing[:12])
                    notes.append(f"缺少 {len(missing)} 个字形：{sample}{'…' if len(missing) > 12 else ''}")
                if summary["needsLargeFont"]:
                    notes.append("使用此字体时，在 lv_conf.h 中设置 LV_FONT_FMT_TXT_LARGE 1。")
            except Exception as error:
                errors.append(str(error))
        else:
            for index, (source, destination) in enumerate(self.image_outputs, 1):
                self.image_started.emit(index - 1)
                try:
                    convert_image(source, destination, self.color)
                    outputs.append(destination)
                    self.image_finished.emit(index - 1, "")
                except Exception as error:
                    errors.append(f"{source.name}：{error}")
                    self.image_finished.emit(index - 1, str(error))
                self.progress.emit(index)
        self.report.emit(outputs, errors, notes)


class ConverterWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.sources = []
        self.image_names = {}
        self.image_plan = []
        self.image_name_error = ""
        self.image_results = {}
        self.last_import = ""
        self.last_font_import = ""
        self.imported_filename = None
        self.imported_identifier = None
        self.custom_font_filename = False
        self.job = None
        self.completed = None
        self.settings = QSettings("LVGL Studio", "Asset Converter")
        self.setWindowTitle("LVGL 9 素材转换器")
        icon = QIcon(str(APP_DIR / "asset_converter.ico"))
        QApplication.setWindowIcon(icon)
        self.setObjectName("window")
        self.setAcceptDrops(True)
        self.setMinimumSize(650, 585)
        self.resize(820, 660)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(14)
        header = QHBoxLayout()
        logo = label()
        logo.setPixmap(icon.pixmap(QSize(40, 40), self.devicePixelRatioF()))
        header.addWidget(logo)
        header.addSpacing(3)
        header.addWidget(label("LVGL 9 素材转换器", "title"), 1)
        switch = QFrame()
        switch.setObjectName("switch")
        modes = QHBoxLayout(switch)
        modes.setContentsMargins(3, 3, 3, 3)
        modes.setSpacing(2)
        self.tabs = QStackedWidget()
        self.mode_buttons = []
        for index, title in enumerate(("图片转换", "字体转换")):
            button = QPushButton(title)
            button.setObjectName("mode")
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.clicked.connect(lambda checked, i=index: self.tabs.setCurrentIndex(i))
            modes.addWidget(button)
            self.mode_buttons.append(button)
        self.mode_buttons[0].setChecked(True)
        header.addWidget(switch)
        root.addLayout(header)

        self.tabs.addWidget(self._image_page())
        self.tabs.addWidget(self._font_page())
        root.addWidget(self.tabs, 1)
        output, layout = card()
        row = QHBoxLayout()
        row.addWidget(label("输出目录", "field"))
        self.open_folder = QPushButton("打开目录")
        self.open_folder.setObjectName("link")
        self.open_folder.clicked.connect(self._open_folder)
        default = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        self.folder = QLineEdit(self.settings.value("outputDirectory", default, type=str))
        self.folder.setAcceptDrops(False)
        self.folder.setAccessibleName("输出目录")
        self.folder.setPlaceholderText("选择或输入输出目录")
        self.browse = QPushButton("浏览…")
        self.browse.clicked.connect(self._select_folder)
        row.addWidget(self.folder, 1)
        row.addWidget(self.browse)
        row.addWidget(self.open_folder)
        layout.addLayout(row)
        root.addWidget(output)

        footer = QHBoxLayout()
        self.status = label("", "muted")
        self.status.setWordWrap(True)
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.export = QPushButton()
        self.export.setObjectName("export")
        self.export.setMinimumSize(144, 39)
        self.export.setToolTip("导出当前任务 (Ctrl+Enter)")
        self.export.clicked.connect(self._export)
        footer.addWidget(self.status, 1)
        self.result_folder = QPushButton("查看文件")
        self.result_folder.setObjectName("link")
        self.result_folder.setToolTip("打开上次导出目录")
        self.result_folder.clicked.connect(self._open_result_folder)
        self.result_folder.hide()
        footer.addWidget(self.result_folder)
        footer.addWidget(self.export)
        root.addLayout(footer)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.hide()
        root.addWidget(self.progress)
        self.tabs.currentChanged.connect(self._switch_mode)
        self.folder.textChanged.connect(self._reset_status)
        QShortcut(QKeySequence.StandardKey.Open, self, activated=self._choose_input)
        for key in ("Ctrl+Return", "Ctrl+Enter"):
            QShortcut(QKeySequence(key), self, activated=self.export.click)
        remove_shortcut = QShortcut(QKeySequence("Delete"), self.images, activated=self._remove_images)
        remove_shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        self._refresh()

    def _switch_mode(self, index):
        self.mode_buttons[index].setChecked(True)
        self._reset_status()

    def _choose_input(self):
        if self.job is None:
            if self.tabs.currentIndex() == 0:
                self._select_images()
            else:
                self._select_font_c()

    def _image_page(self):
        page, layout = card()
        actions = QHBoxLayout()
        actions.addWidget(label("图片队列", "section"))
        self.count = label("", "muted")
        actions.addWidget(self.count)
        actions.addStretch()
        self.remove = QPushButton("移除所选")
        self.remove.setToolTip("移除选中的图片 (Delete)")
        self.remove.clicked.connect(self._remove_images)
        self.clear = QPushButton("清空")
        self.clear.clicked.connect(self._clear_images)
        self.add_more = QPushButton("添加图片…")
        self.add_more.clicked.connect(self._select_images)
        for widget in (self.remove, self.clear, self.add_more):
            actions.addWidget(widget)
        layout.addLayout(actions)
        self.queue = QStackedWidget()
        self.drop = QFrame()
        self.drop.setObjectName("drop")
        empty = QVBoxLayout(self.drop)
        empty.setSpacing(8)
        empty.addStretch()
        picture = label()
        picture.setPixmap(image_artwork(52))
        center = Qt.AlignmentFlag.AlignHCenter
        empty.addWidget(picture, 0, center)
        empty.addWidget(label("将图片拖到这里", "section"), 0, center)
        empty.addWidget(label("支持多选，可导入 PNG、JPEG、SVG 等格式", "muted"), 0, center)
        choose = QPushButton("选择图片…")
        choose.setObjectName("add")
        choose.clicked.connect(self._select_images)
        empty.addSpacing(2)
        empty.addWidget(choose, 0, center)
        empty.addStretch()
        self.queue.addWidget(self.drop)

        listing = QWidget()
        rows = QVBoxLayout(listing)
        rows.setSpacing(5)
        rows.setContentsMargins(0, 0, 0, 0)
        columns = QHBoxLayout()
        columns.setContentsMargins(12, 0, 12, 0)
        columns.addWidget(label("源图片", "muted"), 1)
        columns.addWidget(label("输出文件名（可编辑）", "muted"), 1)
        columns.addSpacing(58)
        rows.addLayout(columns)
        self.images = QListWidget()
        self.images.setAcceptDrops(False)
        self.images.viewport().setAcceptDrops(False)
        self.images.setAccessibleName("待转换图片")
        self.images.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.images.itemSelectionChanged.connect(self._refresh)
        rows.addWidget(self.images)
        self.queue.addWidget(listing)
        layout.addWidget(self.queue, 1)

        settings = QHBoxLayout()
        color_text = QVBoxLayout()
        color_text.addWidget(label("颜色格式 · Color format", "field"))
        self.color_hint = label("", "muted")
        color_text.addWidget(self.color_hint)
        settings.addLayout(color_text, 1)
        self.color = ChoiceBox()
        self.color.setAccessibleName("Color format")
        self.color.setMinimumWidth(156)
        self.color.addItems(COLOR_FORMATS)
        self.color.currentTextChanged.connect(self._update_color)
        settings.addWidget(self.color)
        layout.addLayout(settings)
        self._update_color()
        return page

    def _font_page(self):
        page, layout = card()
        top = QHBoxLayout()
        top.addWidget(label("字体设置", "section"), 1)
        self.new_font = QPushButton("新建字体")
        self.new_font.setToolTip("清空字符，使用字体名和字号命名")
        self.new_font.clicked.connect(self._new_font)
        self.new_font.hide()
        top.addWidget(self.new_font)
        import_font = QPushButton("导入字体 .c…")
        import_font.setToolTip("从已有字体文件恢复字符并追加文字 (Ctrl+O)")
        import_font.clicked.connect(self._select_font_c)
        top.addWidget(import_font)
        layout.addLayout(top)
        fields = QHBoxLayout()
        self.font = ChoiceBox()
        self.font.setAccessibleName("字体")
        self.font.addItems(FONTS)
        self.size = QSpinBox()
        self.size.setAccessibleName("字号")
        self.size.setRange(1, 255)
        self.size.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.size.setValue(24)
        self.size.setSuffix(" px")
        stepper = QWidget()
        steps = QHBoxLayout(stepper)
        steps.setContentsMargins(0, 0, 0, 0)
        steps.setSpacing(4)
        steps.addWidget(self.size, 1)
        for sign, title, change in (("−", "减小字号", self.size.stepDown), ("+", "增大字号", self.size.stepUp)):
            step = QPushButton(sign)
            step.setObjectName("step")
            step.setAccessibleName(title)
            step.setToolTip(title)
            step.setFixedWidth(30)
            step.setAutoRepeat(True)
            step.clicked.connect(change)
            steps.addWidget(step)
        for title, control, stretch in (("字体", self.font, 3), ("字号", stepper, 1)):
            field = QVBoxLayout()
            field.addWidget(label(title, "field"))
            field.addWidget(control)
            fields.addLayout(field, stretch)
        layout.addLayout(fields)
        symbols_row = QHBoxLayout()
        symbols_row.addWidget(label("字符内容 · Symbols", "field"), 1)
        self.char_count = label("", "muted")
        symbols_row.addWidget(self.char_count)
        layout.addLayout(symbols_row)
        self.symbols = QPlainTextEdit()
        self.symbols.setAcceptDrops(False)
        self.symbols.viewport().setAcceptDrops(False)
        self.symbols.setAccessibleName("Symbols")
        self.symbols.setPlaceholderText("输入或粘贴需要的字符，也可以拖入已有字体 .c 后追加。")
        self.symbols.setTabChangesFocus(True)
        layout.addWidget(self.symbols, 1)
        preview = QHBoxLayout()
        self.preview_title = label("字形预览", "field")
        preview.addWidget(self.preview_title)
        preview.addStretch()
        name_label = label("导出文件名", "field")
        self.font_info = QLineEdit()
        self.font_info.setAccessibleName("导出文件名")
        self.font_info.setToolTip("可以省略 .c，清空后恢复默认文件名")
        self.font_info.setClearButtonEnabled(True)
        self.font_info.setAcceptDrops(False)
        name_label.setBuddy(self.font_info)
        preview.addWidget(name_label)
        preview.addWidget(self.font_info, 2)
        self.font_info.textEdited.connect(self._edit_font_filename)
        self.font_info.editingFinished.connect(self._finish_font_filename)
        layout.addLayout(preview)
        self.sample = FontPreview()
        self.sample.setTextFormat(Qt.TextFormat.PlainText)
        self.sample.setObjectName("sample")
        self.sample.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        layout.addWidget(self.sample)
        self.font_families = {}
        for name in FONTS:
            font_id = QFontDatabase.addApplicationFont(str(APP_DIR / "fonts" / f"{name}.ttf"))
            self.font_families[name] = QFontDatabase.applicationFontFamilies(font_id)
        self.font.currentTextChanged.connect(self._update_font)
        self.size.valueChanged.connect(self._update_font)
        self.symbols.textChanged.connect(self._update_font)
        self._update_font()
        return page

    def _update_color(self):
        hints = {
            "RGB565A8": "16 位 RGB565 与独立的 8 位 Alpha 通道。",
            "RGB565": "16 位 RGB，无透明通道。",
            "RGB888": "24 位 RGB，无透明通道。",
            "XRGB8888": "32 位存储，无透明通道。",
            "ARGB8888": "32 位色彩，保留 8 位 Alpha 通道。",
        }
        self.color_hint.setText(hints[self.color.currentText()])
        if hasattr(self, "export"):
            self.image_results.clear()
            for row in range(self.images.count()):
                self._show_image_result(row, "", "")
            self._reset_status()

    def _default_font_filename(self):
        return self.imported_filename or f"{self.font.currentText()}_{self.size.value()}.c"

    def _font_filename(self):
        return output_filename(self.font_info.text() or self._default_font_filename())

    def _font_identifier(self, filename):
        if self.imported_identifier and not self.custom_font_filename:
            return self.imported_identifier
        return font_identifier(Path(filename).stem)

    def _edit_font_filename(self, text):
        self.custom_font_filename = bool(text)
        self._reset_status()

    def _finish_font_filename(self):
        try:
            self.font_info.setText(self._font_filename())
        except ValueError:
            pass  # The inline status explains the invalid name while it is being corrected.

    def _new_font(self):
        self.imported_filename = self.imported_identifier = None
        self.custom_font_filename = False
        self.new_font.hide()
        self.symbols.setPlainText("")
        self.symbols.setFocus()

    def _update_font(self):
        name = self.font.currentText()
        symbols = clean_symbols(self.symbols.document().toRawText())
        self.char_count.setText(f"{len(symbols)} 个不同字符")
        default_name = self._default_font_filename()
        self.font_info.setPlaceholderText(default_name)
        if not self.custom_font_filename and self.font_info.text() != default_name:
            self.font_info.setText(default_name)
        preview_size = min(self.size.value(), 48)
        self.preview_title.setText("字形预览" if preview_size == self.size.value() else "字形预览 · 缩至 48 px")
        family = self.font_families[name]
        if family:
            sample_font = QFont(family[0])
            sample_font.setWeight({"Bold": QFont.Weight.Bold, "Medium": QFont.Weight.Medium,
                                   "Regular": QFont.Weight.Normal}[name.rsplit("_", 1)[1]])
            sample_font.setPixelSize(preview_size)
            self.sample.setFont(sample_font)
        self.sample.setFixedHeight(max(44, self.sample.fontMetrics().height() + 10))
        self.sample.set_sample(symbols[:80] if symbols else "菜单设置  Aa 123")
        if hasattr(self, "export"):
            self._reset_status()

    def _reset_status(self):
        self.status.clear()
        self.result_folder.hide()
        self._refresh()

    def _refresh(self):
        busy = self.job is not None
        self.remove.setEnabled(bool(self.images.selectedItems()) and not busy)
        self.clear.setEnabled(bool(self.sources) and not busy)
        self.count.setText(f"{len(self.sources)} 张")
        self.count.setVisible(bool(self.sources))
        self.queue.setCurrentIndex(int(bool(self.sources)))
        for control in (self.remove, self.clear, self.add_more):
            control.setVisible(bool(self.sources))
        for button in self.mode_buttons:
            button.setEnabled(not busy)
        folder = self.folder.text().strip()
        self.browse.setEnabled(not busy)
        try:
            exists = bool(folder) and Path(folder).expanduser().is_dir()
        except (OSError, RuntimeError, ValueError):
            exists = False
        self.open_folder.setEnabled(exists)
        image_tab = self.tabs.currentIndex() == 0
        ready = self.sources if image_tab else clean_symbols(self.symbols.document().toRawText())
        name_error = self.image_name_error if image_tab else ""
        if not image_tab:
            try:
                identifier = self._font_identifier(self._font_filename())
            except ValueError as error:
                name_error = str(error)
        self.export.setText("正在导出…" if busy else ("导出图片 .c" if image_tab else "导出字体 .c"))
        self.export.setEnabled(bool(ready and folder) and not busy and not name_error)
        if not busy and name_error:
            self.status.setText(name_error)
        elif not busy and not self.status.text():
            if not ready:
                self.status.setText("等待添加图片" if image_tab else "等待输入字符")
            elif not folder:
                self.status.setText("请选择输出目录")
            else:
                self.status.setText(f"准备导出 {len(self.sources)} 张图片" if image_tab else f"字体声明：LV_FONT_DECLARE({identifier});")

    def _add_images(self, names):
        unsupported, duplicates = [], 0
        existing = set(self.sources)
        for name in names:
            source = Path(name)
            if source.suffix.lower() not in IMAGE_SUFFIXES or not source.is_file():
                unsupported.append(source.name)
            elif source not in existing:
                existing.add(source)
                self.sources.append(source)
            else:
                duplicates += 1
        self._sync_queue()
        messages = []
        if unsupported:
            messages.append(f"已跳过 {len(unsupported)} 个不支持的文件：{unsupported[0]}")
        if duplicates:
            messages.append(f"{duplicates} 张图片已在队列中")
        self.status.setText(" · ".join(messages))
        self._refresh()

    def _sync_queue(self):
        for row, (source, target) in enumerate(image_exports(self.sources, Path("."))):
            item = self.images.item(row)
            if item is None:
                item = QListWidgetItem()
                item.setSizeHint(QSize(0, 43))
                self.images.addItem(item)
                entry = QWidget()
                fields = QHBoxLayout(entry)
                fields.setContentsMargins(10, 3, 10, 3)
                source_label = label(source.name)
                source_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
                source_label.setToolTip(str(source))
                fields.addWidget(source_label, 1)
                field = QLineEdit()
                field.setAccessibleName(f"{source.name} 的输出文件名")
                field.setAcceptDrops(False)
                field.setClearButtonEnabled(True)
                field.textEdited.connect(lambda text, path=source: self._edit_image_name(path, text))
                field.editingFinished.connect(lambda path=source, editor=field: self._finish_image_name(path, editor))
                fields.addWidget(field, 1)
                result = label("", "queueStatus")
                result.setFixedWidth(52)
                result.setAlignment(Qt.AlignmentFlag.AlignCenter)
                fields.addWidget(result)
                self.images.setItemWidget(item, entry)
            else:
                field = self.images.itemWidget(item).layout().itemAt(1).widget()
            field.setPlaceholderText(target.name)
            field.setText(self.image_names.get(source, target.name))
            item.setData(Qt.ItemDataRole.AccessibleTextRole, source.name)
            self._finish_image_name(source, field)
            self._show_image_result(row, *self.image_results.get(source, ("", "")))
        self._update_image_plan()

    def _show_image_result(self, row, state, detail):
        if row >= self.images.count():
            return
        entry = self.images.itemWidget(self.images.item(row))
        result = entry.layout().itemAt(2).widget()
        result.setText(state)
        result.setToolTip(detail)
        result.setProperty("state", "error" if state == "失败" else "success" if state == "完成" else "")
        result.style().unpolish(result)
        result.style().polish(result)

    def _image_started(self, row):
        self._show_image_result(row, "转换中", "")
        self.status.setText(f"正在转换 {row + 1} / {len(self.sources)} · {self.sources[row].name}")

    def _image_finished(self, row, error):
        state = "失败" if error else "完成"
        self.image_results[self.sources[row]] = (state, error or "已导出")
        self._show_image_result(row, state, error or "已导出")

    def _update_image_plan(self):
        try:
            self.image_plan = image_exports(self.sources, Path("."), self.image_names)
            self.image_name_error = ""
        except ValueError as error:
            self.image_plan = []
            self.image_name_error = str(error)

    def _edit_image_name(self, source, text):
        self.image_results.pop(source, None)
        self._show_image_result(self.sources.index(source), "", "")
        if text:
            self.image_names[source] = text
        else:
            self.image_names.pop(source, None)
        self._update_image_plan()
        field = self.images.itemWidget(self.images.item(self.sources.index(source))).layout().itemAt(1).widget()
        try:
            output_filename(text or field.placeholderText())
            invalid = False
        except ValueError:
            invalid = True
        field.setProperty("invalid", invalid)
        field.style().unpolish(field)
        field.style().polish(field)
        self._reset_status()

    def _finish_image_name(self, source, field):
        try:
            name = output_filename(self.image_names.get(source) or field.placeholderText())
        except ValueError as error:
            field.setToolTip(str(error))
            return
        field.setText(name)
        field.setToolTip(f"LV_IMAGE_DECLARE({image_identifier(Path(name).stem)});\n清空可恢复默认文件名")

    def _select_images(self):
        extensions = " ".join(f"*{suffix}" for suffix in sorted(IMAGE_SUFFIXES))
        names, _ = QFileDialog.getOpenFileNames(
            self, "选择图片", self.last_import, f"图片文件 ({extensions})"
        )
        if names:
            self.last_import = str(Path(names[0]).parent)
            self._add_images(names)

    def _select_font_c(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, "导入 LVGL 字体", self.last_font_import or self.folder.text(), "C 源文件 (*.c)"
        )
        if filename:
            self._import_font_c(Path(filename))

    def _import_font_c(self, path: Path):
        try:
            imported = read_font_c(path)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "无法导入字体", str(error))
            return

        self.last_font_import = str(path.parent)
        self.imported_filename = path.name
        self.imported_identifier = imported.identifier
        self.custom_font_filename = False
        self.new_font.show()
        self.tabs.setCurrentIndex(1)
        if imported.font:
            self.font.setCurrentText(imported.font)
        if imported.size:
            self.size.setValue(imported.size)

        self.symbols.setPlainText(imported.symbols)
        self.symbols.moveCursor(QTextCursor.MoveOperation.End)
        self.symbols.setFocus()
        self.symbols.ensureCursorVisible()

        status = f"已从 {path.name} 导入 {len(imported.symbols)} 个字符，可继续追加。"
        if not (imported.font and imported.size):
            status += " 请确认字体和字号。"
        self.status.setText(status)

    def _remove_images(self):
        rows = sorted((self.images.row(item) for item in self.images.selectedItems()), reverse=True)
        for row in rows:
            self.image_names.pop(self.sources[row], None)
            self.image_results.pop(self.sources[row], None)
            self.images.takeItem(row)
            del self.sources[row]
        self._sync_queue()
        self._reset_status()

    def _clear_images(self):
        self.sources.clear()
        self.image_names.clear()
        self.image_results.clear()
        self._update_image_plan()
        self.images.clear()
        self._reset_status()

    def _select_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择输出目录", self.folder.text())
        if folder:
            self.folder.setText(folder)

    def _open_folder(self):
        folder = Path(self.folder.text().strip()).expanduser().resolve()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _open_result_folder(self):
        if self.completed and self.completed[0]:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.completed[0][0].parent)))

    def dragEnterEvent(self, event):
        if not self.job and any(url.isLocalFile() for url in event.mimeData().urls()):
            self._highlight_drop(True)
            event.acceptProposedAction()

    def _highlight_drop(self, active):
        self.drop.setProperty("hovering", active)
        self.drop.style().unpolish(self.drop)
        self.drop.style().polish(self.drop)
        self.drop.update()

    def dragLeaveEvent(self, event):
        self._highlight_drop(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._highlight_drop(False)
        if not self.job:
            names = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
            if len(names) == 1 and Path(names[0]).suffix.lower() == ".c":
                self._import_font_c(Path(names[0]))
                event.acceptProposedAction()
            elif names:
                self.tabs.setCurrentIndex(0)
                self._add_images(names)
                event.acceptProposedAction()

    def _export(self):
        if self.job or not self.export.isEnabled():
            return
        try:
            folder = Path(self.folder.text().strip()).expanduser().resolve()
            folder.mkdir(parents=True, exist_ok=True)
        except (ValueError, OSError, RuntimeError) as error:
            QMessageBox.warning(self, "无法创建输出目录", str(error))
            return

        images, font_options = [], None
        if self.tabs.currentIndex() == 0:
            images = [(source, folder / target.name) for source, target in self.image_plan]
            targets = [destination for _, destination in images]
        else:
            font, size = self.font.currentText(), self.size.value()
            target = folder / self._font_filename()
            targets = [target]
            identifier = self._font_identifier(target.name)
            font_options = font, size, self.symbols.document().toRawText(), target, identifier

        existing = [target.name for target in targets if target.exists()]
        if existing:
            summary = "\n".join(existing[:8])
            if len(existing) > 8:
                summary += f"\n另有 {len(existing) - 8} 个同名文件"
            answer = QMessageBox.question(
                self, "覆盖文件", f"以下文件已存在。是否覆盖？\n\n{summary}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

        self.completed = None
        self.result_folder.hide()
        if images:
            self.image_results.clear()
            for row in range(self.images.count()):
                self._show_image_result(row, "等待", "")
        self.job = ConversionJob(images, self.color.currentText(), font_options, self)
        self.job.report.connect(self._store_report)
        self.job.progress.connect(self.progress.setValue)
        self.job.image_started.connect(self._image_started)
        self.job.image_finished.connect(self._image_finished)
        self.job.finished.connect(self._finish)
        self.tabs.setEnabled(False)
        self.folder.setReadOnly(True)
        self.status.setText("正在转换…")
        self.progress.setRange(0, len(images))
        self.progress.setValue(0)
        self.progress.show()
        self._refresh()
        self.job.start()

    def _store_report(self, outputs, errors, notes):
        self.completed = outputs, errors, notes

    def _finish(self):
        self.job.deleteLater()
        self.job = None
        self.tabs.setEnabled(True)
        self.folder.setReadOnly(False)
        self.progress.hide()
        outputs, errors, notes = self.completed
        if outputs:
            self.settings.setValue("outputDirectory", str(outputs[0].parent))
            self.result_folder.show()
        status = f"已导出 {len(outputs)} 个 .c 文件"
        if len(outputs) == 1:
            status = f"已导出 {outputs[0].name}"
        if errors:
            status += f" · {len(errors)} 个失败"
        self.status.setText(status)
        self._refresh()
        if errors or notes:
            message = QMessageBox(self)
            message.setWindowTitle("转换结果")
            message.setIcon(QMessageBox.Icon.Warning if errors else QMessageBox.Icon.Information)
            message.setTextFormat(Qt.TextFormat.PlainText)
            message.setText(status)
            message.setInformativeText("\n".join(notes + errors[:3]))
            if len(errors) > 3:
                message.setDetailedText("\n".join(errors))
            message.exec()

    def closeEvent(self, event):
        if self.job:
            self.status.setText("正在写入文件，转换完成后即可关闭。")
            event.ignore()
        else:
            super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("LVGL 9 素材转换器")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setStyleSheet(STYLES)
    window = ConverterWindow()
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
