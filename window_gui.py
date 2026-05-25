"""PyQt5 UI for the ROS2 Workspace Manager with improved styling and UX."""

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QMessageBox, QCheckBox,
    QFileDialog, QGroupBox,
    QSpinBox, QToolBar, QAction, QLineEdit, QTextEdit,
    QStatusBar, QComboBox, QSplitter, QStyle, QProgressBar,
    QTableWidget, QTableWidgetItem, QHeaderView, QDialog,
    QGraphicsView, QGraphicsScene, QMenu, QGraphicsRectItem, QGraphicsTextItem,
    QListWidget,QAbstractItemView,QFormLayout,QListWidgetItem,QInputDialog
)
from PyQt5.QtCore import Qt, QProcess, QSize, QPointF, QRectF
from PyQt5.QtGui import QPen, QBrush, QColor, QFont, QPolygonF, QWheelEvent
import os
import re
import yaml
import xml.etree.ElementTree as ET
import shutil
import logging
import sys

def get_resource_path(filename):
    # 获取可执行文件所在目录
    if getattr(sys, 'frozen', False):
        # 打包后的环境（PyInstaller）
        base_dir = os.path.dirname(sys.executable)
    else:
        # 开发环境
        base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, filename)

class LaunchAction:
    def __init__(self, action_type="Node"):
        self.action_type = action_type  # 'Node', 'Include', 'Arg'
        self.package = ""
        self.executable = ""
        self.name = ""
        self.parameters = {}  # {key: value}
        self.launch_file = "" # 如果是 Include 类型

class LaunchItemWidget(QWidget):
    def __init__(self, action: LaunchAction, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 2, 10, 2)
        
        info_layout = QVBoxLayout()
        
        if action.action_type == "Node":
            icon = "🔘"
            # 如果解析不到 executable，显示 package 名或 "Unknown"
            display_exec = action.executable if action.executable else (action.package if action.package else "unknown_node")
            main_text = f"<b style='color:#005FB8; font-size:12px;'>{display_exec}</b>"
            
            name_info = f" (as {action.name})" if action.name and action.name != action.executable else ""
            sub_text = f"<span style='color:#666;'>Pkg: {action.package if action.package else 'N/A'}{name_info}</span>"
        else:
            icon = "📂"
            # 确保 Include 也有内容显示
            display_file = action.launch_file if action.launch_file else "Include Action"
            main_text = f"<b style='color:#D48806; font-size:12px;'>{display_file}</b>"
            sub_text = "<span style='color:#666;'>Included Launch File</span>"

        title_label = QLabel(main_text)
        sub_label = QLabel(sub_text)
        sub_label.setStyleSheet("font-size: 10px;")
        
        info_layout.addWidget(title_label)
        info_layout.addWidget(sub_label)
        
        icon_label = QLabel(icon)
        layout.addWidget(icon_label)
        layout.addLayout(info_layout)
        layout.addStretch()


class LaunchEditorDialog(QDialog):
    def __init__(self, file_path, parent=None):
        super().__init__(parent)
        self.file_path = file_path
        self.actions = [] 
        # 注意：这里不再在构造函数里设布局，全部交给 setup_ui 处理
        self.setup_ui()
        self.parse_launch_file()

    def setup_ui(self):
        self.setWindowTitle(f"编辑 Launch: {os.path.basename(self.file_path)}")
        self.resize(950, 650)
        
        # --- 核心修复：创建一个顶级布局，不要在创建时传入 self ---
        master_layout = QVBoxLayout(self) 

        # 中间部分：分割窗
        splitter = QSplitter(Qt.Horizontal)
        
        # 左侧：列表
        left_container = QWidget()
        left_vbox = QVBoxLayout(left_container)
        left_vbox.addWidget(QLabel("<b>启动顺序 (可直接拖拽排序):</b>"))
        
        self.list_widget = QListWidget()
        self.list_widget.setDragDropMode(QAbstractItemView.InternalMove)
        self.list_widget.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list_widget.currentRowChanged.connect(self.show_properties)
        left_vbox.addWidget(self.list_widget)
        
        # 右侧：属性面板
        self.prop_group = QGroupBox("节点参数详情")
        self.prop_layout = QFormLayout(self.prop_group)
        
        self.name_edit = QLineEdit()
        self.pkg_edit = QLineEdit()
        self.exec_edit = QLineEdit()
        self.param_table = QTableWidget(0, 2)
        self.param_table.setHorizontalHeaderLabels(["参数名", "参数值"])
        self.param_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        
        self.prop_layout.addRow("节点名称 (name):", self.name_edit)
        self.prop_layout.addRow("程序包 (package):", self.pkg_edit)
        self.prop_layout.addRow("可执行文件 (exec):", self.exec_edit)
        self.prop_layout.addRow(QLabel("<b>参数列表 (Parameters):</b>"), QWidget()) # 占位
        self.prop_layout.addRow(self.param_table)
        
        splitter.addWidget(left_container)
        splitter.addWidget(self.prop_group)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        
        master_layout.addWidget(splitter)

        # 底部按钮
        btn_layout = QHBoxLayout()
        self.save_btn = QPushButton("保存修改并写回文件")
        self.save_btn.setMinimumHeight(40)
        self.save_btn.setStyleSheet("background-color: #2e7d32; color: white; font-weight: bold;")
        self.save_btn.clicked.connect(self.save_launch)
        
        cancel_btn = QPushButton("取消")
        cancel_btn.setMinimumHeight(40)
        cancel_btn.clicked.connect(self.reject)

        # --- 左侧列表下方：添加/删除节点按钮 ---
        node_btn_layout = QHBoxLayout()
        self.add_node_btn = QPushButton("➕ 添加节点/包含")
        self.del_node_btn = QPushButton("➖ 删除选中")
        node_btn_layout.addWidget(self.add_node_btn)
        node_btn_layout.addWidget(self.del_node_btn)
        left_vbox.addLayout(node_btn_layout)
        
        # 绑定节点操作
        self.add_node_btn.clicked.connect(self.add_new_action)
        self.del_node_btn.clicked.connect(self.delete_current_action)

        # --- 右侧参数表格下方：添加/删除参数按钮 ---
        param_btn_layout = QHBoxLayout()
        self.add_param_btn = QPushButton("➕ 添加参数")
        self.del_param_btn = QPushButton("➖ 删除参数")
        param_btn_layout.addWidget(self.add_param_btn)
        param_btn_layout.addWidget(self.del_param_btn)
        
        # 将按钮插入到属性布局中（在表格下方）
        self.prop_layout.addRow(param_btn_layout)
        
        # 绑定参数操作
        self.add_param_btn.clicked.connect(self.add_parameter)
        self.del_param_btn.clicked.connect(self.delete_parameter)
        
        # 实时同步：当表格内容改变时，更新数据模型
        self.param_table.itemChanged.connect(self.sync_params_to_action)
        self.name_edit.textChanged.connect(self.sync_field_to_action)
        self.pkg_edit.textChanged.connect(self.sync_field_to_action)
        self.exec_edit.textChanged.connect(self.sync_field_to_action)


        
        btn_layout.addStretch()
        btn_layout.addWidget(cancel_btn)
        btn_layout.addWidget(self.save_btn)
        master_layout.addLayout(btn_layout)

    def parse_launch_file(self):
        ext = os.path.splitext(self.file_path)[1]
        if ext == '.xml':
            self._parse_xml()
        elif ext == '.py':
            self._parse_python()
        self.refresh_list()
    
    def add_new_action(self):
        """弹出选择框：添加 Node 还是 Include"""
        choice, ok = QInputDialog.getItem(self, "添加项", "选择类型:", ["Node", "Include"], 0, False)
        if ok and choice:
            new_action = LaunchAction(choice)
            if choice == "Node":
                new_action.executable = "new_node"
                new_action.package = "your_package"
            else:
                new_action.launch_file = "new_launch.launch.py"
            
            self.actions.append(new_action)
            self.refresh_list()
            # 选中最后一项
            self.list_widget.setCurrentRow(len(self.actions) - 1)

    def delete_current_action(self):
        """删除当前选中的节点"""
        row = self.list_widget.currentRow()
        if row < 0: return
        
        reply = QMessageBox.question(self, "确认删除", f"确定要从启动序列中移除该项吗？",
                                   QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.actions.pop(row)
            self.refresh_list()
    def add_parameter(self):
        """在表格中新增一行参数"""
        row = self.list_widget.currentRow()
        if row < 0: return
        
        action = self.actions[row]
        if action.action_type != "Node": return
        
        # 在数据模型中添加
        param_name = "new_param"
        action.parameters[param_name] = "value"
        
        # 刷新属性面板
        self.show_properties(row)

    def delete_parameter(self):
        """删除选中的参数行"""
        current_p_row = self.param_table.currentRow()
        if current_p_row < 0: return
        
        key_item = self.param_table.item(current_p_row, 0)
        if not key_item: return
        
        action = self.actions[self.list_widget.currentRow()]
        if key_item.text() in action.parameters:
            del action.parameters[key_item.text()]
        
        self.param_table.removeRow(current_p_row)

    def sync_params_to_action(self):
        """当表格单元格编辑完成，同步到 action 对象"""
        row = self.list_widget.currentRow()
        if row < 0: return
        action = self.actions[row]
        
        new_params = {}
        for r in range(self.param_table.rowCount()):
            k = self.param_table.item(r, 0)
            v = self.param_table.item(r, 1)
            if k and v:
                new_params[k.text()] = v.text()
        action.parameters = new_params

    def sync_field_to_action(self):
        
        """同步输入框内容到模型，并局部刷新列表显示"""
        row = self.list_widget.currentRow()
        if row < 0: return

        if not self.list_widget.hasFocus() and not self.name_edit.hasFocus() \
           and not self.pkg_edit.hasFocus() and not self.exec_edit.hasFocus():
            return
        action = self.actions[row]
        
        if action.action_type == "Node":
            action.name = self.name_edit.text()
            action.package = self.pkg_edit.text()
            action.executable = self.exec_edit.text()
        else:
            action.launch_file = self.name_edit.text()
        
        # 刷新左侧列表的文字显示（不重建整个列表，防止丢失焦点）
        item = self.list_widget.item(row)
        widget = self.list_widget.itemWidget(item)
        if widget:
            # 简单重新渲染 Widget
            new_widget = LaunchItemWidget(action)
            self.list_widget.setItemWidget(item, new_widget)

    def _parse_python(self):
        """
        完整增强版解析器：
        1. 建立全局变量映射表（溯源）
        2. 识别真正被 add_action 激活的节点（过滤死代码）
        3. 智能处理 os.path.join 和 get_package_share_directory
        4. 兼容 Node 和 IncludeLaunchDescription 混合解析
        """
        try:
            with open(self.file_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # --- 第一步：建立变量映射表 (溯源基础) ---
            self.variable_map = {}
            # 匹配 package_name = 'xxx' 或 robot_name = "xxx"
            assignments = re.findall(r'^[ \t]*([a-zA-Z0-9_]+)\s*=\s*[\'"](.*?)[\'"]', content, re.MULTILINE)
            for var, val in assignments:
                self.variable_map[var] = val
            
            # 特殊处理：尝试获取 package_share 变量（如果有的话）
            share_matches = re.findall(r'([a-zA-Z0-9_]+)\s*=\s*get_package_share_directory\([\'"](.*?)[\'"]\)', content)
            for var, pkg in share_matches:
                # 这里为了溯源方便，直接存入包名
                self.variable_map[var] = pkg

            # --- 第二步：寻找被“激活”的 Action 变量名 ---
            active_vars = set()
            # 模式 1: ld.add_action(var_name)
            add_action_matches = re.findall(r'\.add_action\s*\(\s*([a-zA-Z0-9_]+)\s*\)', content)
            active_vars.update(add_action_matches)
            # 模式 2: return LaunchDescription([var1, var2])
            ld_list_match = re.search(r'LaunchDescription\s*\(\s*\[(.*?)\]\s*\)', content, re.DOTALL)
            if ld_list_match:
                vars_in_list = re.findall(r'([a-zA-Z0-9_]+)', ld_list_match.group(1))
                active_vars.update(vars_in_list)

            # --- 第三步：按顺序解析所有定义的 Action ---
            self.actions = []
            # 匹配: 变量名 = Node(...) 或 变量名 = IncludeLaunchDescription(...)
            # 同时也捕获没有变量名的直接定义: Node(...)
            pattern = r'(?:([a-zA-Z0-9_]+)\s*=\s*)?(Node|IncludeLaunchDescription)\s*\((.*?)\)'
            
            for match in re.finditer(pattern, content, re.DOTALL):
                var_name = match.group(1)
                action_type = match.group(2)
                block = match.group(3)
                
                # 过滤：如果该 Action 有变量名但未被激活，则视为死代码，跳过
                if var_name and var_name not in active_vars:
                    continue

                if action_type == "Node":
                    action = LaunchAction("Node")
                    action.package = self._extract_py_arg(block, 'package')
                    action.executable = self._extract_py_arg(block, 'executable')
                    action.name = self._extract_py_arg(block, 'name') or action.executable
                    
                    # --- 增强：参数提取 ---
                    # 匹配 parameters=[{...}] 或 parameters=[var_name]
                    param_blob_match = re.search(r'parameters\s*=\s*\[\s*(.*?)\s*\]', block, re.DOTALL)
                    if param_blob_match:
                        blob = param_blob_match.group(1).strip()
                        if blob.startswith('{'):
                            # 如果是直接定义的字典内容
                            dict_content = re.search(r'\{(.*)\}', blob, re.DOTALL)
                            if dict_content:
                                action.parameters = self._parse_complex_dict(dict_content.group(1))
                        elif blob in self.variable_map:
                            # 如果引用的是外部定义的变量名
                            # 这里需要你去 content 搜索该变量名的定义，暂时先简化处理
                            pass
                    
                    self.actions.append(action)

                elif action_type == "IncludeLaunchDescription":
                    action = LaunchAction("Include")
                    
                    # 路径提取策略 1: 寻找 PythonLaunchDescriptionSource 内部的路径
                    file_match = re.search(r'PythonLaunchDescriptionSource\s*\(\s*(.*?)\s*\)', block, re.DOTALL)
                    raw_path_expr = file_match.group(1) if file_match else block
                    
                    # 使用溯源逻辑获取最终文件名
                    full_path = self._trace_value(raw_path_expr)
                    action.launch_file = os.path.basename(full_path)
                    
                    # 如果上面失败了，保底方案：找 block 里最后一个带引号的 .py/.xml 字符串
                    if not action.launch_file or "." not in action.launch_file:
                        fallback_paths = re.findall(r'[\'"]([a-zA-Z0-9_\-\.\/]+?\.(?:py|xml|yaml))[\'"]', block)
                        if fallback_paths:
                            action.launch_file = os.path.basename(fallback_paths[-1])

                    action.name = action.launch_file if action.launch_file else "included_launch"
                    
                    # 解析 launch_arguments={...}
                    arg_match = re.search(r'launch_arguments\s*=\s*\{(.*?)\}', block, re.DOTALL)
                    if arg_match:
                        action.parameters = self._parse_complex_dict(arg_match.group(1))
                    
                    self.actions.append(action)

        except Exception as e:
            print(f"解析 Python Launch 发生异常: {e}")

    def _trace_value(self, expr):
        """递归解析变量和 os.path.join"""
        expr = expr.strip()
        
        # 处理 os.path.join(...)
        if "os.path.join" in expr:
            # 提取括号内的所有参数片段
            inner = re.search(r'os\.path\.join\s*\((.*)\)', expr, re.DOTALL)
            if inner:
                parts = inner.group(1).split(',')
                path_segments = []
                for p in parts:
                    clean_p = p.strip()
                    # 递归溯源每一个片段
                    seg = self._trace_value(clean_p)
                    if seg: path_segments.append(seg)
                return "/".join(path_segments)
        
        # 处理 get_package_share_directory('pkg')
        pkg_share_match = re.search(r'get_package_share_directory\s*\([\'"](.*?)[\'"]\)', expr)
        if pkg_share_match:
            return pkg_share_match.group(1) # 返回包名作为占位

        # 处理带引号的字符串直接量
        str_match = re.search(r'[\'"](.*?)[\'"]', expr)
        if str_match:
            return str_match.group(1)
            
        # 处理纯变量名
        if expr in self.variable_map:
            return self.variable_map[expr]
            
        return expr # 原样返回

    def _parse_complex_dict(self, dict_content):
        """解析字典内容：支持 'key': value, 'key': 'value', 'key': var"""
        params = {}
        # 匹配 key (带引号) 和 value (可能是引号字符串、变量、或函数调用)
        # 使用非贪婪匹配获取到逗号或末尾
        pairs = re.findall(r'[\'"](.*?)[\'"]\s*:\s*(.*?)(?:,|$)', dict_content, re.DOTALL)
        for k, v in pairs:
            val = v.strip()
            # 溯源处理，去除可能的 .items() 或其他 Python 尾缀
            val = val.replace('.items()', '')
            params[k] = self._trace_value(val)
        return params



    def _parse_xml(self):
        try:
            tree = ET.parse(self.file_path)
            root = tree.getroot()
            
            # 遍历所有子元素，保持原有顺序
            for child in root:
                if child.tag == 'node':
                    action = LaunchAction("Node")
                    action.package = child.get('pkg', '')
                    action.executable = child.get('exec', '')
                    action.name = child.get('name', '')
                    self.actions.append(action)
                elif child.tag == 'include':
                    action = LaunchAction("Include")
                    action.launch_file = child.get('file', '')
                    self.actions.append(action)
        except Exception as e:
            print(f"XML解析失败: {e}")
    def _extract_py_arg(self, block, key):
        """通用提取函数，支持单引号、双引号、以及末尾逗号"""
        match = re.search(rf"{key}\s*=\s*['\"](.*?)['\"]", block)
        return match.group(1) if match else ""

    def refresh_list(self):
        self.list_widget.clear()
        for action in self.actions:
            item = QListWidgetItem(self.list_widget)
            item.setData(Qt.UserRole, action) # 绑定原始数据
            item.setSizeHint(QSize(0, 60))
            widget = LaunchItemWidget(action)
            self.list_widget.setItemWidget(item, widget)

    def show_properties(self, row):
        if row < 0: return
        item = self.list_widget.item(row)
        action = item.data(Qt.UserRole)
        
        # --- 核心修复：临时阻塞信号，防止 setText 触发 sync_field_to_action ---
        self.name_edit.blockSignals(True)
        self.pkg_edit.blockSignals(True)
        self.exec_edit.blockSignals(True)
        self.param_table.blockSignals(True) # 如果参数表也有联动，也需要阻塞

        # 清空并重新根据类型设置 UI 状态
        if action.action_type == "Node":
            self.pkg_edit.setEnabled(True)
            self.exec_edit.setEnabled(True)
            self.name_edit.setText(action.name if action.name else "")
            self.pkg_edit.setText(action.package)
            self.exec_edit.setText(action.executable)
            self.prop_group.setTitle(f"节点详情: {action.executable}")
            
            # 填充参数表格
            self.param_table.setRowCount(0)
            for k, v in action.parameters.items():
                r = self.param_table.rowCount()
                self.param_table.insertRow(r)
                self.param_table.setItem(r, 0, QTableWidgetItem(str(k)))
                self.param_table.setItem(r, 1, QTableWidgetItem(str(v)))
        else:
            self.pkg_edit.setEnabled(False)
            self.exec_edit.setEnabled(False)
            self.name_edit.setText(action.launch_file)
            self.pkg_edit.clear()
            self.exec_edit.clear()
            self.param_table.setRowCount(0)
            self.prop_group.setTitle(f"包含文件详情")

        
        self.param_table.setRowCount(0)
        for k, v in action.parameters.items():
            r = self.param_table.rowCount()
            self.param_table.insertRow(r)
            
            # Key 保持文本
            self.param_table.setItem(r, 0, QTableWidgetItem(k))
            
            # Value 处理：如果包含路径特征，显示为模块化按钮/下拉框
            if "/" in str(v) or "share" in str(v):
                container = QWidget()
                h_layout = QHBoxLayout(container)
                h_layout.setContentsMargins(2, 2, 2, 2)
                
                # 模拟模块化显示：[os.path.join] [Package Dropdown] [File Name]
                lbl_join = QLabel("path:")
                combo_pkg = QComboBox()
                # 这里可以填入工作空间所有包名
                combo_pkg.addItem(v.split('/')[0] if '/' in str(v) else "select pkg") 
                edit_file = QLineEdit(os.path.basename(str(v)))
                
                h_layout.addWidget(lbl_join)
                h_layout.addWidget(combo_pkg)
                h_layout.addWidget(edit_file)
                self.param_table.setCellWidget(r, 1, container)
            else:
                self.param_table.setItem(r, 1, QTableWidgetItem(str(v)))



        # --- 恢复信号 ---
        self.name_edit.blockSignals(False)
        self.pkg_edit.blockSignals(False)
        self.exec_edit.blockSignals(False)
        self.param_table.blockSignals(False)

    def save_launch(self):
        """保存逻辑 (目前先打印顺序，你可以根据上一轮回复接入文件写入)"""
        # 同步 UI 顺序
        updated_actions = []
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            updated_actions.append(item.data(Qt.UserRole))
        
        self.actions = updated_actions
        print(f"新的启动顺序: {[a.name for a in self.actions]}")
        QMessageBox.information(self, "保存", "顺序已更新（后台逻辑已同步）")
        self.accept()





class ZoomableGraphicsView(QGraphicsView):
    """支持鼠标滚轮缩放的 QGraphicsView"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorUnderMouse)
        self.zoom_factor = 1.15

    def wheelEvent(self, event: QWheelEvent):
        """处理鼠标滚轮事件进行缩放"""
        if event.angleDelta().y() > 0:
            # 向上滚动，放大
            self.scale(self.zoom_factor, self.zoom_factor)
        else:
            # 向下滚动，缩小
            self.scale(1 / self.zoom_factor, 1 / self.zoom_factor)
        event.accept()


class ClickableNodeItem(QGraphicsRectItem):
    """可点击的节点图形项，支持选中状态和高亮"""
    def __init__(self, rect, package_name, is_selected, theme_name, parent=None):
        super().__init__(rect, parent)
        self.package_name = package_name
        self.is_initially_selected = is_selected
        self.theme_name = theme_name
        self.highlight_type = None  # None, 'incoming'(黄色), 'outgoing'(红色)
        self.text_item = None
        
        # 设置标志
        self.setFlag(QGraphicsRectItem.ItemIsSelectable, True)
        self.setAcceptHoverEvents(True)
        
        # 设置初始颜色
        self._update_colors()
    
    def _update_colors(self):
        """根据状态更新颜色"""
        if self.isSelected():
            # 选中状态 - 使用绿色
            color_bg = QColor(50, 180, 50)
            color_border = QColor(100, 220, 100)
            text_color = QColor(255, 255, 255)
        elif self.highlight_type == 'incoming':
            # 指向选中节点的节点 - 使用黄色
            color_bg = QColor(220, 180, 30)
            color_border = QColor(255, 220, 80)
            text_color = QColor(255, 255, 255)
        elif self.highlight_type == 'outgoing':
            # 选中节点指向的节点 - 使用红色
            color_bg = QColor(220, 60, 60)
            color_border = QColor(255, 100, 100)
            text_color = QColor(255, 255, 255)
        elif self.is_initially_selected:
            # 初始选中的包（从包列表选中的）
            if self.theme_name == 'light':
                color_bg = QColor(25, 118, 210)
                color_border = QColor(208, 208, 208)
                text_color = QColor(255, 255, 255)
            else:
                color_bg = QColor(94, 129, 172)
                color_border = QColor(59, 66, 82)
                text_color = QColor(255, 255, 255)
        else:
            # 普通状态
            if self.theme_name == 'light':
                color_bg = QColor(255, 255, 255)
                color_border = QColor(208, 208, 208)
                text_color = QColor(33, 33, 33)
            else:
                color_bg = QColor(42, 47, 58)
                color_border = QColor(59, 66, 82)
                text_color = QColor(230, 230, 230)
        
        self.setBrush(QBrush(color_bg))
        pen = QPen(color_border)
        pen.setWidth(3 if self.isSelected() else 2 if self.highlight_type else 1)
        self.setPen(pen)
        
        # 更新文本颜色
        if self.text_item:
            self.text_item.setDefaultTextColor(text_color)
    
    def set_highlight_type(self, highlight_type):
        """设置高亮类型：None, 'incoming'(黄色), 'outgoing'(红色)"""
        self.highlight_type = highlight_type
        self._update_colors()
    
    def mousePressEvent(self, event):
        """处理鼠标点击事件"""
        if event.button() == Qt.LeftButton:
            # 获取当前场景
            if self.scene():
                # 先取消所有节点的选中状态
                for node in self.scene().node_items.values():
                    if node != self and node.isSelected():
                        node.setSelected(False)
                        node._update_colors()
                
                # 切换当前节点的选中状态
                self.setSelected(not self.isSelected())
                self._update_colors()
                
                # 通知场景更新相关节点高亮
                self.scene().update_node_highlights()
        
        super().mousePressEvent(event)
    
    def hoverEnterEvent(self, event):
        """鼠标悬停进入"""
        self.setCursor(Qt.PointingHandCursor)
        super().hoverEnterEvent(event)
    
    def hoverLeaveEvent(self, event):
        """鼠标悬停离开"""
        self.setCursor(Qt.ArrowCursor)
        super().hoverLeaveEvent(event)



class DependencyGraphDialog(QDialog):
    def __init__(self, workspace_packages, all_deps_map, selected_main=None, theme='dark', parent=None):
        super().__init__(parent)
        self.setWindowTitle('ROS 2 依赖关系深度分析')
        self.resize(1000, 700)
        
        self.workspace_packages = set(workspace_packages)
        self.all_deps_map = all_deps_map # 包含所有依赖的完整映射
        self.selected_main = selected_main or []
        self.theme_name = theme
        
        self.show_system_deps = False
        self.filter_text = ""
        
        self.setup_ui()
        self.update_graph()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        
        # 工具栏
        toolbar = QHBoxLayout()
        self.sys_deps_cb = QCheckBox("显示系统依赖 (如 rclcpp, std_msgs)")
        self.sys_deps_cb.toggled.connect(self.update_graph)
        
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("过滤节点名称...")
        self.search_edit.textChanged.connect(self.update_graph)
        
        toolbar.addWidget(self.sys_deps_cb)
        toolbar.addStretch()
        toolbar.addWidget(QLabel("搜索过滤:"))
        toolbar.addWidget(self.search_edit)
        layout.addLayout(toolbar)
        
        # 绘图区域
        self.view = ZoomableGraphicsView()
        layout.addWidget(self.view)

    def update_graph(self):
        show_sys = self.sys_deps_cb.isChecked()
        filter_txt = self.search_edit.text().lower()
        
        nodes_to_show = set()
        edges_to_show = []
        
        # 确定起始节点：如果选了包则从选中的开始，否则显示全部
        start_nodes = self.selected_main if self.selected_main else self.workspace_packages
        
        # 简单的宽度优先搜索（BFS）来收集节点和边
        stack = list(start_nodes)
        visited = set()
        
        while stack:
            pkg = stack.pop()
            if pkg in visited: continue
            visited.add(pkg)
            
            # 过滤逻辑
            if filter_txt and filter_txt not in pkg.lower():
                continue
            
            nodes_to_show.add(pkg)
            
            deps = self.all_deps_map.get(pkg, set())
            for dep in deps:
                is_sys = dep not in self.workspace_packages
                if is_sys and not show_sys:
                    continue
                
                if filter_txt and filter_txt not in dep.lower():
                    continue
                
                nodes_to_show.add(dep)
                edges_to_show.append((pkg, dep))
                if not is_sys: # 如果是工作空间包，继续向下挖掘依赖
                    stack.append(dep)

        # 重新构建 Scene
        scene = self.parent()._build_dependency_scene(nodes_to_show, edges_to_show, set(self.selected_main))
        self.view.setScene(scene)


class DependencyGraphScene(QGraphicsScene):
    """依赖关系图场景，管理节点高亮和边的颜色"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.node_items = {}  # package_name -> ClickableNodeItem
        self.edges = []  # [(src_name, dest_name), ...]
        self.edge_items = []  # 存储边的图形项 [(line_item, arrow_item, src, dest), ...]
        self.theme_name = 'dark'
    
    def update_node_highlights(self):
        """更新所有节点的高亮状态和边的颜色"""
        # 获取当前选中的节点
        selected_nodes = set()
        for node_item in self.node_items.values():
            if node_item.isSelected():
                selected_nodes.add(node_item.package_name)
        
        if not selected_nodes:
            # 如果没有选中节点，清除所有高亮和边的颜色
            for node_item in self.node_items.values():
                node_item.set_highlight_type(None)
            self._reset_edge_colors()
            return
        
        # 对于选中的节点，区分入边和出边
        selected_node = list(selected_nodes)[0]  # 只支持单选
        incoming_nodes = set()  # 指向选中节点的节点（黄色）
        outgoing_nodes = set()  # 选中节点指向的节点（红色）
        
        for src, dest in self.edges:
            if dest == selected_node:
                incoming_nodes.add(src)
            if src == selected_node:
                outgoing_nodes.add(dest)
        
        # 更新所有节点的高亮状态
        for package_name, node_item in self.node_items.items():
            if package_name in selected_nodes:
                # 选中的节点不设置高亮
                node_item.set_highlight_type(None)
            elif package_name in incoming_nodes:
                # 指向选中节点的节点 - 黄色
                node_item.set_highlight_type('incoming')
            elif package_name in outgoing_nodes:
                # 选中节点指向的节点 - 红色
                node_item.set_highlight_type('outgoing')
            else:
                # 其他节点取消高亮
                node_item.set_highlight_type(None)
        
        # 更新边的颜色
        self._update_edge_colors(selected_node, incoming_nodes, outgoing_nodes)
    
    def _reset_edge_colors(self):
        """重置所有边为默认颜色"""
        default_color = QColor(136, 192, 208) if self.theme_name == 'dark' else QColor(100, 100, 100)
        default_pen = QPen(default_color)
        default_pen.setWidth(1)
        
        for line_item, arrow_item, _, _ in self.edge_items:
            line_item.setPen(default_pen)
            if arrow_item:
                arrow_item.setPen(default_pen)
                arrow_item.setBrush(QBrush(default_color))
    
    def _update_edge_colors(self, selected_node, incoming_nodes, outgoing_nodes):
        """更新边的颜色"""
        default_color = QColor(136, 192, 208) if self.theme_name == 'dark' else QColor(100, 100, 100)
        yellow_color = QColor(255, 220, 80)  # 黄色 - 指向选中节点的边
        red_color = QColor(255, 100, 100)    # 红色 - 选中节点指向的边
        
        for line_item, arrow_item, src, dest in self.edge_items:
            if dest == selected_node and src in incoming_nodes:
                # 指向选中节点的边 - 黄色
                pen = QPen(yellow_color)
                pen.setWidth(2)
                line_item.setPen(pen)
                if arrow_item:
                    arrow_item.setPen(pen)
                    arrow_item.setBrush(QBrush(yellow_color))
            elif src == selected_node and dest in outgoing_nodes:
                # 选中节点指向的边 - 红色
                pen = QPen(red_color)
                pen.setWidth(2)
                line_item.setPen(pen)
                if arrow_item:
                    arrow_item.setPen(pen)
                    arrow_item.setBrush(QBrush(red_color))
            else:
                # 其他边 - 默认颜色
                pen = QPen(default_color)
                pen.setWidth(1)
                line_item.setPen(pen)
                if arrow_item:
                    arrow_item.setPen(pen)
                    arrow_item.setBrush(QBrush(default_color))



class CreatePackageDialog(QDialog):
    def __init__(self, available_packages, workspace_packages=None, parent=None):
        super().__init__(parent)
        self.available_packages = sorted(available_packages)
        self.workspace_packages = set(workspace_packages or [])
        
        # 1. 持久化存储已选中的包，防止搜索时丢失
        self.selected_packages = set() 
        
        self.all_rows = []
        for pkg in self.available_packages:
            self.all_rows.append((pkg, pkg in self.workspace_packages))
            
        # 2. 确保这里的方法名和下面定义的一模一样
        self.setup_ui()

    def setup_ui(self):
        self.setWindowTitle("创建新 ROS 2 功能包")
        self.resize(600, 500)
        layout = QVBoxLayout(self)

        # === 表单字段 ===
        form_layout = QFormLayout()
        self.name_edit = QLineEdit()
        self.type_combo = QComboBox()
        self.type_combo.addItems(["ament_cmake", "ament_python"])
        form_layout.addRow("包名:", self.name_edit)
        form_layout.addRow("构建类型:", self.type_combo)
        layout.addLayout(form_layout)

        layout.addWidget(QLabel("<b>依赖项 (Dependencies):</b>"))

        # === 搜索与过滤栏 ===
        filter_layout = QHBoxLayout()
        self.search_bar = QLineEdit()
        self.search_bar.setPlaceholderText("🔍 搜索依赖包...")
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["全部", "仅工作空间", "仅系统"])
        filter_layout.addWidget(QLabel("过滤:"))
        filter_layout.addWidget(self.filter_combo)
        filter_layout.addWidget(self.search_bar)
        layout.addLayout(filter_layout)

        # === 依赖列表 ===
        self.dep_list = QTableWidget(0, 2)
        self.dep_list.setHorizontalHeaderLabels(["选择", "包名"])
        self.dep_list.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.dep_list.verticalHeader().setVisible(False)
        self.dep_list.setSelectionBehavior(QTableWidget.SelectRows)
        self.dep_list.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.dep_list)

        # === 按钮 ===
        btn_layout = QHBoxLayout()
        cancel_btn = QPushButton("取消")
        create_btn = QPushButton("创建")
        create_btn.clicked.connect(self.accept)
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(cancel_btn)
        btn_layout.addWidget(create_btn)
        layout.addLayout(btn_layout)

        # === 连接信号 ===
        self.search_bar.textChanged.connect(self.apply_filter)
        self.filter_combo.currentIndexChanged.connect(self.apply_filter)

        # 初始填充
        self.apply_filter()

    def _on_cb_toggled(self, state, pkg_name):
        """当复选框被点击时，更新持久化集合"""
        if state == Qt.Checked:
            self.selected_packages.add(pkg_name)
        else:
            self.selected_packages.discard(pkg_name)

    def apply_filter(self):
        """根据搜索词和过滤器更新表格"""
        search_text = self.search_bar.text().strip().lower()
        filter_mode = self.filter_combo.currentIndex()  # 0:全部, 1:WS, 2:系统

        filtered = []
        for pkg, is_ws in self.all_rows:
            if filter_mode == 1 and not is_ws: continue
            if filter_mode == 2 and is_ws: continue
            if search_text and search_text not in pkg.lower(): continue
            filtered.append((pkg, is_ws))

        self.dep_list.setRowCount(len(filtered))
        
        # 填充表格时，断开之前的信号连接，防止初始化时的逻辑干扰
        for row_idx, (pkg, is_ws) in enumerate(filtered):
            cb = QCheckBox()
            
            # 根据持久化集合恢复勾选状态
            if pkg in self.selected_packages:
                cb.setChecked(True)
            
            # 绑定信号
            cb.stateChanged.connect(lambda state, p=pkg: self._on_cb_toggled(state, p))

            container = QWidget()
            hlayout = QHBoxLayout(container)
            hlayout.addWidget(cb)
            hlayout.setAlignment(Qt.AlignCenter)
            hlayout.setContentsMargins(0, 0, 0, 0)
            self.dep_list.setCellWidget(row_idx, 0, container)

            display_name = f"{pkg} ({'工作空间' if is_ws else '系统'})"
            item = QTableWidgetItem(display_name)
            if not is_ws:
                item.setForeground(QColor(100, 100, 100))
            self.dep_list.setItem(row_idx, 1, item)

    def get_data(self):
        """返回所有被选中的包（无论当前是否可见）"""
        return {
            'name': self.name_edit.text().strip(),
            'type': self.type_combo.currentText(),
            'dependencies': sorted(list(self.selected_packages))
        }





class WorkspaceManagerGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.workspace_root = None
        self.package_checkboxes = {}
        self.config_file =get_resource_path('./config.yaml')
        self.load_config()
        self.build_process = None
        self.theme_name = self.config.get('theme', 'dark')
        self.setupUI()
        # 应用主题
        try:
            self.apply_theme(self.theme_name)
        except Exception:
            pass
        self.package_dependencies = {}  # 存储包的依赖关系
        self.reverse_dependencies = {}  # 存储反向依赖关系
        self.always_on_top = False  # 添加一个标志来跟踪窗口是否置顶

        # 如果配置文件中有工作空间路径，则加载它
        if self.config.get('workspace_path'):
            self.workspace_root = self.config['workspace_path']
            self.workspace_path.setText(self.workspace_root)
            self.refresh_packages()

    def get_package_dependencies(self, package_xml_path):
        """解析package.xml获取依赖关系"""
        try:
            tree = ET.parse(package_xml_path)
            root = tree.getroot()
            deps = set()

            # 检查所有类型的依赖
            for dep_type in ['depend', 'build_depend', 'build_export_depend',
                             'exec_depend', 'test_depend']:
                for dep in root.findall(dep_type):
                    if dep.text:
                        deps.add(dep.text)
            return deps
        except (ET.ParseError, AttributeError):
            return set()
    
    def get_system_packages(self):
        """获取系统中所有已安装的 ROS 2 包名"""
        try:
            import subprocess
            result = subprocess.run(['ros2', 'pkg', 'list'], 
                                    capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                # 每行格式: package_name path，我们只取包名
                packages = set(line.split()[0] for line in result.stdout.strip().splitlines() if line.strip())
                return packages
            else:
                print("警告: 无法运行 'ros2 pkg list'")
                return set()
        except Exception as e:
            print(f"获取系统包失败: {e}")
            return set()

    def get_package_size(self, package_path):
        """计算包文件夹的大小"""
        try:
            total_size = 0
            seen_inodes = set()  # 用于避免硬链接重复计算
            
            for dirpath, dirnames, filenames in os.walk(package_path):
                # 跳过一些常见的大型缓存目录
                dirnames[:] = [d for d in dirnames if d not in ['.git', '__pycache__', '.pytest_cache', 'build', '.vscode']]
                
                for filename in filenames:
                    filepath = os.path.join(dirpath, filename)
                    try:
                        # 获取文件状态
                        stat_info = os.lstat(filepath)  # 使用lstat避免跟随符号链接
                        
                        # 检查是否是硬链接（避免重复计算）
                        inode = (stat_info.st_dev, stat_info.st_ino)
                        if inode in seen_inodes:
                            continue
                        seen_inodes.add(inode)
                        
                        # 只计算常规文件的大小
                        if os.path.isfile(filepath) and not os.path.islink(filepath):
                            total_size += stat_info.st_size
                        elif os.path.islink(filepath):
                            # 符号链接本身的大小（链接路径的长度）
                            total_size += len(os.readlink(filepath))
                            
                    except (OSError, IOError):
                        # 跳过无法访问的文件
                        continue
            return total_size
        except Exception:
            return 0

    def format_size(self, size_bytes):
        """格式化文件大小显示"""
        if size_bytes == 0:
            return "0 B"
        elif size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:  # 小于1MB
            return f"{size_bytes / 1024:.1f} KB"
        else:  # 大于等于1MB
            return f"{size_bytes / (1024 * 1024):.1f} MB"

    def confirm_and_delete_package(self, package_name):
        """删除前的安全确认"""
        reply = QMessageBox.warning(
            self, 
            '危险操作', 
            f"确定要永久删除功能包 '{package_name}' 吗？\n这将删除磁盘上的所有源码文件且无法恢复！",
            QMessageBox.Yes | QMessageBox.No, 
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            self.delete_package_files(package_name)

    def delete_package_files(self, package_name):
        """执行物理删除"""
        try:
            # 1. 找到包的路径（利用之前的查找逻辑或通过 package.xml 定位）
            src_dir = os.path.join(self.workspace_root, 'src')
            target_path = None
            
            # 遍历查找包所在的具体文件夹
            for root, dirs, files in os.walk(src_dir):
                if 'package.xml' in files:
                    if self.get_package_name_from_xml(os.path.join(root, 'package.xml')) == package_name:
                        target_path = root
                        break
            
            if target_path and os.path.exists(target_path):
                # 2. 物理删除
                shutil.rmtree(target_path)
                
                # 3. 提示并刷新
                self.status.showMessage(f"已成功删除 {package_name}")
                self.refresh_packages()  # 自动更新 UI 列表
                QMessageBox.information(self, "成功", f"功能包 '{package_name}' 已从磁盘移除。")
            else:
                QMessageBox.critical(self, "错误", "未找到该包的源路径。")
                
        except Exception as e:
            QMessageBox.critical(self, "删除失败", f"错误原因: {str(e)}")
    def load_config(self):
        try:
            with open(self.config_file, 'r') as f:
                self.config = yaml.safe_load(f)
        except (FileNotFoundError, yaml.YAMLError):
            # 默认配置
            self.config = {
                'workspace_path': '',
                'last_selected_packages': [],
                'symlink_install': True,
                'always_on_top': False,  # 添加新的配置项
                'parallel_workers': os.cpu_count() or 8,
                'theme': 'dark',
                'type': 'auto',
            }

    def save_config(self):
        self.config['workspace_path'] = self.workspace_root or ''
        self.config['last_selected_packages'] = [
            pkg for pkg, cb in self.package_checkboxes.items()
            if cb.isChecked()
        ]
        self.config['symlink_install'] = self.symlink_check.isChecked()
        self.config['always_on_top'] = self.always_on_top  # 保存置顶状态
        # 保存并同步并行编译线程数
        try:
            self.config['parallel_workers'] = int(self.workers_spin.value())
        except Exception:
            self.config['parallel_workers'] = os.cpu_count() or 8
        # 保存主题
        try:
            self.config['theme'] = self.theme_combo.currentData() or self.theme_name
        except Exception:
            self.config['theme'] = self.theme_name
        # 保存构建类型（使用 data 存储）
        try:
            self.config['type'] = self.build_type_combo.currentData()
        except Exception:
            self.config['type'] = 'auto'

        os.makedirs(os.path.dirname(self.config_file), exist_ok=True)
        with open(self.config_file, 'w') as f:
            yaml.dump(self.config, f)

    def setupUI(self):
        self.setWindowTitle('ROS2 Workspace Manager')
        self.setMinimumSize(980, 680)

        # Toolbar
        self.toolbar = QToolBar('工具栏')
        self.toolbar.setIconSize(QSize(18, 18))
        # 使用纯文字工具按钮，避免主题图标依赖
        self.toolbar.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.addToolBar(self.toolbar)
        self._create_toolbar_actions()

        # Central widget and layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)

        # Workspace + Search header
        header_layout = QHBoxLayout()
        self.workspace_label = QLabel('工作空间:')
        self.workspace_path = QLabel('未选择')
        header_layout.addWidget(self.workspace_label)
        header_layout.addWidget(self.workspace_path, stretch=1)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText('搜索包...')
        self.search_edit.textChanged.connect(self._apply_search_filter)
        header_layout.addWidget(self.search_edit)
        layout.addLayout(header_layout)

        # Splitter with packages (left) and logs (right)
        splitter = QSplitter()

        # Packages panel
        packages_group = QGroupBox('包列表')
        packages_layout = QVBoxLayout()
        # 表格形式展示包
        self.packages_table = QTableWidget(0, 3)
        self.packages_table.setHorizontalHeaderLabels(['选择', '包名', '包大小'])
        header = self.packages_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.packages_table.setAlternatingRowColors(True)
        self.packages_table.setShowGrid(True)
        self.packages_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.packages_table.customContextMenuRequested.connect(self.show_package_context_menu)
        packages_layout.addWidget(self.packages_table)
        packages_group.setLayout(packages_layout)
        splitter.addWidget(packages_group)

        # Log panel
        self.log_group = QGroupBox('构建日志')
        log_layout = QVBoxLayout()
        self.log_text = QTextEdit(readOnly=True)
        self.log_text.setPlaceholderText('编译输出将在此显示...')
        log_layout.addWidget(self.log_text)
        self.log_group.setLayout(log_layout)
        splitter.addWidget(self.log_group)
        # 默认让包列表占据更大的横向空间
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 2)
        try:
            splitter.setSizes([800, 400])
        except Exception:
            pass
        layout.addWidget(splitter)

        # Build options row
        options_layout = QHBoxLayout()
        options_layout.setContentsMargins(0, 6, 0, 6)
        self.symlink_check = QCheckBox('符号链接安装 (symlink)')
        self.symlink_check.setChecked(self.config.get('symlink_install', True))
        options_layout.addWidget(self.symlink_check)

        # 构建类型（Release/Debug/让CMakeLists决定）紧邻 symlink 选项
        options_layout.addWidget(QLabel('构建类型'))
        self.build_type_combo = QComboBox()
        self.build_type_combo.addItem('让CMakeLists决定', 'auto')
        self.build_type_combo.addItem('Release', 'Release')
        self.build_type_combo.addItem('Debug', 'Debug')
        bt = self.config.get('type', 'auto')
        if bt not in ['auto', 'Release', 'Debug']:
            bt = 'auto'
        idx_bt = self.build_type_combo.findData(bt)
        if idx_bt >= 0:
            self.build_type_combo.setCurrentIndex(idx_bt)
        self.build_type_combo.currentIndexChanged.connect(self.save_config)
        options_layout.addWidget(self.build_type_combo)

        self.always_on_top_btn = QPushButton('置顶窗口')
        self.always_on_top_btn.setCheckable(True)
        self.always_on_top_btn.setChecked(self.config.get('always_on_top', False))
        self.always_on_top_btn.clicked.connect(self.toggle_always_on_top)
        options_layout.addWidget(self.always_on_top_btn)

        options_layout.addWidget(QLabel('并行线程'))
        self.workers_spin = QSpinBox()
        self.workers_spin.setMinimum(1)
        max_workers = os.cpu_count() or 32
        self.workers_spin.setMaximum(max_workers)
        self.workers_spin.setValue(int(self.config.get('parallel_workers', max_workers)))
        self.workers_spin.valueChanged.connect(self.save_config)
        options_layout.addWidget(self.workers_spin)

        options_layout.addWidget(QLabel('主题'))
        self.theme_combo = QComboBox()
        self.theme_combo.addItem('浅色', 'light')
        self.theme_combo.addItem('深色', 'dark')
        idx = self.theme_combo.findData(self.theme_name)
        if idx >= 0:
            self.theme_combo.setCurrentIndex(idx)
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        options_layout.addWidget(self.theme_combo)

        # ROS_DISTRO 显示（只读）
        ros_distro = os.environ.get('ROS_DISTRO') or '未知'
        self.ros_distro_label = QLabel(f'ROS_DISTRO: {ros_distro}')
        options_layout.addWidget(self.ros_distro_label)

        # push primary actions to the far right
        options_layout.addStretch(1)

        # Secondary + Primary buttons (same row, aligned height)
        buttons_row = QHBoxLayout()
        buttons_row.setSpacing(8)

        self.clean_secondary_btn = QPushButton('清理')
        self.clean_secondary_btn.setObjectName('cleanSecondaryBtn')
        self.clean_secondary_btn.setFixedHeight(36)
        self.clean_secondary_btn.setMinimumWidth(120)
        self.clean_secondary_btn.clicked.connect(self.clean_workspace)
        buttons_row.addWidget(self.clean_secondary_btn)

        self.build_primary_btn = QPushButton('编译所选')
        self.build_primary_btn.setObjectName('buildPrimaryBtn')
        self.build_primary_btn.setFixedHeight(36)
        self.build_primary_btn.setMinimumWidth(140)
        self.build_primary_btn.clicked.connect(self.build_package)
        buttons_row.addWidget(self.build_primary_btn)

        options_layout.addLayout(buttons_row)

        layout.addLayout(options_layout)

        # Status bar
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.progress = QProgressBar()
        self.progress.setMaximum(0)
        self.progress.setVisible(False)
        self.status.addPermanentWidget(self.progress)

        # Apply stored always-on-top
        self.always_on_top = self.config.get('always_on_top', False)
        if self.always_on_top:
            self.set_always_on_top(True)

        # footer removed; build button lives in options row for aligned height

    def toggle_always_on_top(self):
        """切换窗口置顶状态"""
        self.always_on_top = self.always_on_top_btn.isChecked()
        self.set_always_on_top(self.always_on_top)
        self.save_config()

    def set_always_on_top(self, on_top):
        """设置窗口置顶状态"""
        flags = self.windowFlags()
        if on_top:
            self.setWindowFlags(flags | Qt.WindowStaysOnTopHint)
            self.always_on_top_btn.setText('取消置顶')
        else:
            self.setWindowFlags(flags & ~Qt.WindowStaysOnTopHint)
            self.always_on_top_btn.setText('置顶窗口')
        self.show()  # 需要重新显示窗口以应用新的标志

        # 使用X11特定API设置窗口置顶
        try:
            if hasattr(self.windowHandle(), 'setProperty'):
                # 设置X11属性
                self.windowHandle().setProperty("_NET_WM_STATE_ABOVE", on_top)
        except Exception as e:
            print(f"无法设置X11窗口属性: {e}")

    def _create_toolbar_actions(self):
        """创建工具栏动作并绑定（文字按钮）。"""

        

        act_select_ws = QAction('选择工作空间', self)
        act_select_ws.triggered.connect(self.select_workspace)
        self.toolbar.addAction(act_select_ws)

        act_create_pkg = QAction('新建功能包', self)
        act_create_pkg.triggered.connect(self.show_create_package_dialog)
        self.toolbar.addAction(act_create_pkg)

        act_refresh = QAction('刷新', self)
        act_refresh.triggered.connect(self.refresh_packages)
        self.toolbar.addAction(act_refresh)

        self.toolbar.addSeparator()

        act_select_all = QAction('全选', self)
        act_select_all.triggered.connect(self.select_all_packages)
        self.toolbar.addAction(act_select_all)

        act_deselect_all = QAction('全不选', self)
        act_deselect_all.triggered.connect(self.deselect_all_packages)
        self.toolbar.addAction(act_deselect_all)

        self.toolbar.addSeparator()

        # 依赖关系图
        act_graph = QAction('依赖关系图', self)
        act_graph.triggered.connect(self.show_dependency_graph)
        self.toolbar.addAction(act_graph)

        self.toolbar.addSeparator()

        # 仅保留“停止编译”在工具栏；构建/清理移动到底部
        self.act_stop = QAction('停止编译', self)
        self.act_stop.triggered.connect(self.stop_build)
        self.act_stop.setEnabled(False)
        self.toolbar.addAction(self.act_stop)

    def show_create_package_dialog(self):
        if not self.workspace_root:
            QMessageBox.warning(self, "错误", "请先选择工作空间！")
            return

        # 获取工作空间包
        workspace_pkgs = set(self.package_checkboxes.keys())
        
        # 获取系统包
        system_pkgs = self.get_system_packages()  # ← 确保你已定义此方法（见上文）

        # 合并去重
        all_available_pkgs = workspace_pkgs | system_pkgs

        # 弹出增强版对话框
        dialog = CreatePackageDialog(
            available_packages=all_available_pkgs,
            workspace_packages=workspace_pkgs,
            parent=self
        )
        if dialog.exec_() == QDialog.Accepted:
            data = dialog.get_data()
            if not data['name']:
                QMessageBox.warning(self, "错误", "包名不能为空！")
                return
            self.run_create_pkg_command(data)

    def run_create_pkg_command(self, data):
        if not self.workspace_root:
            return

        pkg_name = data['name']
        build_type = data['type']
        dependencies = data['dependencies']

        cmd = ['ros2', 'pkg', 'create', '--build-type', build_type, pkg_name]
        if dependencies:
            cmd.extend(['--dependencies'] + dependencies)

        src_path = os.path.join(self.workspace_root, 'src')
        process = QProcess(self)
        process.setWorkingDirectory(src_path)
        process.start(cmd[0], cmd[1:])

        # 等待完成并处理结果
        def on_finished(exit_code, exit_status):
            if exit_code == 0:
                # ✅ 创建成功 → 自动补全依赖（关键修复！）
                pkg_dir = os.path.join(src_path, pkg_name)
                self._inject_dependencies_into_package(pkg_dir, build_type, dependencies)
                QMessageBox.information(self, "成功", f"功能包 '{pkg_name}' 创建成功！")
                self.refresh_packages()
            else:
                err = bytes(process.readAllStandardError()).decode('utf-8', 'ignore')
                QMessageBox.critical(self, "错误", f"创建失败:\n{err}")

        process.finished.connect(on_finished)

    def _inject_dependencies_into_package(self, pkg_dir, build_type, deps):
        """修复版：向新建的包中注入所有依赖项"""
        if not deps:
            return

        deps = sorted(list(set(deps)))

        try:
            # --- 1. 更新 package.xml (保持不变，确保所有依赖都写入 XML) ---
            package_xml = os.path.join(pkg_dir, 'package.xml')
            if os.path.exists(package_xml):
                import xml.etree.ElementTree as ET
                tree = ET.parse(package_xml)
                root = tree.getroot()
                dep_tag = 'depend' if build_type == 'ament_cmake' else 'exec_depend'
                
                existing_deps = {elem.text for elem in root.findall(dep_tag)}
                for dep in deps:
                    if dep not in existing_deps:
                        el = ET.SubElement(root, dep_tag)
                        el.text = dep
                tree.write(package_xml, encoding='utf-8', xml_declaration=True)

            # --- 2. 如果是 ament_cmake，深度修复 CMakeLists.txt ---
            if build_type == 'ament_cmake':
                cmake_file = os.path.join(pkg_dir, 'CMakeLists.txt')
                if os.path.exists(cmake_file):
                    with open(cmake_file, 'r', encoding='utf-8') as f:
                        content = f.read()
                        lines = content.splitlines(keepends=True)

                    new_lines = []
                    find_pkg_added = False
                    
                    for line in lines:
                        new_lines.append(line)
                        
                        # 找到 ament_cmake 的位置作为插入点
                        if not find_pkg_added and 'find_package(ament_cmake REQUIRED)' in line:
                            # 只插入那些【原本不在文件中】的依赖
                            missing_deps = [d for d in deps if f'find_package({d} REQUIRED)' not in content and d != 'ament_cmake']
                            
                            if missing_deps:
                                new_lines.append("\n# Added missing dependencies by Workspace Manager\n")
                                for dep in missing_deps:
                                    new_lines.append(f'find_package({dep} REQUIRED)\n')
                            find_pkg_added = True

                        # 修复 ament_target_dependencies 部分
                        if 'ament_target_dependencies(' in line:
                            if ')' in line:
                                idx = line.rfind(')')
                                # 检查现有的 target 依赖，避免括号内也重复
                                existing_content = line[:idx]
                                # 只添加当前行没有的依赖
                                to_add = [d for d in deps if d not in existing_content]
                                if to_add:
                                    deps_str = " " + " ".join(to_add)
                                    new_lines[-1] = existing_content + deps_str + line[idx:]

                    with open(cmake_file, 'w', encoding='utf-8') as f:
                        f.writelines(new_lines)

        except Exception as e:
            print(f"[警告] 自动注入依赖失败: {e}")

    # def show_create_package_dialog(self):
    #     if not self.workspace_root:
    #         QMessageBox.warning(self, "错误", "请先选择工作空间！")
    #         return

    #     # 弹出对话框
    #     dialog = CreatePackageDialog(self.package_checkboxes.keys(), self)
    #     if dialog.exec_() == QDialog.Accepted:
    #         data = dialog.get_data()
    #         if not data['name']:
    #             QMessageBox.warning(self, "错误", "包名不能为空！")
    #             return
    #         self.run_create_pkg_command(data)

    # def run_create_pkg_command(self, data):
    #     # 构建 ros2 pkg create 命令
    #     cmd = [
    #         'ros2', 'pkg', 'create',
    #         '--build-type', data['type'],
    #         data['name']
    #     ]
        
    #     if data['dependencies']:
    #         cmd.append('--dependencies')
    #         cmd.extend(data['dependencies'])

    #     # 在 src 目录下执行
    #     src_path = os.path.join(self.workspace_root, 'src')
        
    #     # 使用 QProcess 执行或简单的 os.system (推荐 QProcess 以保持 UI 响应)
    #     process = QProcess(self)
    #     process.setWorkingDirectory(src_path)
    #     process.start(cmd[0], cmd[1:])
        
    #     if process.waitForFinished(5000):
    #         if process.exitCode() == 0:
    #             QMessageBox.information(self, "成功", f"功能包 {data['name']} 创建成功！")
    #             self.refresh_packages() # 自动刷新列表
    #         else:
    #             err = bytes(process.readAllStandardError()).decode()
    #             QMessageBox.critical(self, "错误", f"创建失败:\n{err}")
    #     else:
    #         QMessageBox.critical(self, "错误", "创建进程超时。")


    def _on_theme_changed(self):
        """主题切换处理。"""
        theme = self.theme_combo.currentData()
        self.theme_name = theme
        self.apply_theme(theme)
        self.save_config()

    def apply_theme(self, theme_name: str):
        """应用主题（light/dark）。"""
        try:
            qss_name = get_resource_path('style_dark.qss') if theme_name == 'dark' else get_resource_path('style_light.qss')
            qss_path = os.path.join(qss_name)
            if os.path.exists(qss_path):
                with open(qss_path, 'r', encoding='utf-8') as f:
                    self.setStyleSheet(f.read())
            else:
                self.setStyleSheet('')
        except Exception as exc:
            print(f'Failed to apply theme: {exc}')

    def select_all_packages(self):
        for checkbox in self.package_checkboxes.values():
            checkbox.setChecked(True)

    def deselect_all_packages(self):
        for checkbox in self.package_checkboxes.values():
            checkbox.setChecked(False)

    def select_workspace(self):
        dir_path = QFileDialog.getExistingDirectory(self, 'Select Workspace Root')
        if dir_path:
            self.workspace_root = dir_path
            self.workspace_path.setText(dir_path)
            self.refresh_packages()
            self.save_config()

    def get_package_name_from_xml(self, package_xml_path):
        try:
            tree = ET.parse(package_xml_path)
            root = tree.getroot()
            return root.find('name').text
        except (ET.ParseError, AttributeError):
            return None

    def refresh_packages(self):
        if not self.workspace_root:
            QMessageBox.warning(self, 'Error', 'Please select workspace first!')
            return

        src_dir = os.path.join(self.workspace_root, 'src')
        if not os.path.exists(src_dir):
            QMessageBox.warning(self, 'Error', 'src directory not found!')
            return

        # 清空现有的表格条目
        try:
            self.packages_table.setRowCount(0)
        except Exception:
            pass
        self.package_checkboxes.clear()
        self.package_dependencies.clear()
        self.reverse_dependencies.clear()

        # 第一遍：收集所有包和它们的依赖
        available_packages = {}
        package_paths = {}  # 存储包路径用于计算大小
        for root, dirs, files in os.walk(src_dir):
            if 'package.xml' in files:
                package_xml_path = os.path.join(root, 'package.xml')
                package_name = self.get_package_name_from_xml(package_xml_path)
                if package_name:
                    available_packages[package_name] = package_xml_path
                    package_paths[package_name] = root  # 存储包的根目录路径
                    self.package_dependencies[package_name] = set()
                    self.reverse_dependencies[package_name] = set()

        # 存储所有包（包括系统包名）
        self.all_known_dependencies = {} 

        # 第二遍：构建依赖关系
        for package_name, xml_path in available_packages.items():
            deps = self.get_package_dependencies(xml_path)
            # 保存原始所有依赖，不再只取 intersection
            self.package_dependencies[package_name] = deps
            
            # 记录哪些是工作空间包，哪些是系统包
            for d in deps:
                if d not in available_packages:
                    # 标记为系统依赖
                    pass 

            # 构建反向依赖（仅限工作空间内，用于勾选逻辑）
            workspace_deps = deps.intersection(available_packages.keys())
            for dep in workspace_deps:
                self.reverse_dependencies[dep].add(package_name)

        # 填充表格
        for package_name in sorted(available_packages.keys()):
            row = self.packages_table.rowCount()
            self.packages_table.insertRow(row)

            # 选择列：复选框（居中显示）
            checkbox = QCheckBox()
            if package_name in self.config.get('last_selected_packages', []):
                checkbox.setChecked(True)
            checkbox.stateChanged.connect(
                lambda state, pkg=package_name: self.on_package_checkbox_changed(pkg, state)
            )
            
            # 创建一个容器widget来让复选框居中
            checkbox_widget = QWidget()
            checkbox_layout = QHBoxLayout(checkbox_widget)
            checkbox_layout.addWidget(checkbox)
            checkbox_layout.setAlignment(Qt.AlignCenter)
            checkbox_layout.setContentsMargins(0, 0, 0, 0)
            
            self.packages_table.setCellWidget(row, 0, checkbox_widget)

            # 包名列
            item = QTableWidgetItem(package_name)
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            self.packages_table.setItem(row, 1, item)

            # 包大小列
            package_path = package_paths[package_name]
            package_size = self.get_package_size(package_path)
            size_text = self.format_size(package_size)
            size_item = QTableWidgetItem(size_text)
            size_item.setFlags(size_item.flags() & ~Qt.ItemIsEditable)
            self.packages_table.setItem(row, 2, size_item)

            self.package_checkboxes[package_name] = checkbox

        # 应用搜索过滤
        try:
            self._apply_search_filter(self.search_edit.text())
        except Exception:
            pass


    def build_package(self):
        """使用 QProcess 启动编译并将日志实时输出到右侧面板。"""
        if not self.workspace_root:
            QMessageBox.warning(self, 'Error', 'Please select workspace first!')
            return

        selected_packages = [
            pkg for pkg, cb in self.package_checkboxes.items() if cb.isChecked()
        ]
        if not selected_packages:
            QMessageBox.warning(self, 'Error', 'Please select at least one package!')
            return

        cmd = ['colcon', 'build']
        if self.symlink_check.isChecked():
            cmd.append('--symlink-install')
        workers = int(self.config.get('parallel_workers', os.cpu_count() or 8))
        cmd.extend(['--parallel-workers', str(workers)])
        # 构建类型（CMAKE_BUILD_TYPE）
        build_type = self.config.get('type', 'auto')
        if build_type in ['Release', 'Debug']:
            cmd.extend(['--cmake-args', f'-DCMAKE_BUILD_TYPE={build_type}'])
        cmd.extend(['--packages-select'])
        cmd.extend(selected_packages)

        # 准备 UI
        self.log_text.clear()
        self.status.showMessage('开始编译...')
        self.progress.setVisible(True)
        self._set_building_ui_state(True)

        # 启动进程
        self.build_process = QProcess(self)
        self.build_process.setProgram(cmd[0])
        self.build_process.setArguments(cmd[1:])
        self.build_process.setWorkingDirectory(self.workspace_root)
        self.build_process.readyReadStandardOutput.connect(self._read_build_stdout)
        self.build_process.readyReadStandardError.connect(self._read_build_stderr)
        self.build_process.finished.connect(self._on_build_finished)
        self.build_process.errorOccurred.connect(self._on_build_error)
        self.build_process.start()
        if not self.build_process.waitForStarted(3000):
            self._append_log('[错误] 无法启动构建进程。')
            self.progress.setVisible(False)
            self._set_building_ui_state(False)

    def stop_build(self):
        """停止当前编译。"""
        if self.build_process and self.build_process.state() != QProcess.NotRunning:
            self.build_process.kill()
            self.build_process.waitForFinished(1000)
            self.status.showMessage('已停止编译')
            self.progress.setVisible(False)
            self._set_building_ui_state(False)

    def _append_log(self, text: str):
        self.log_text.append(text.rstrip())

    def _read_build_stdout(self):
        data = bytes(self.build_process.readAllStandardOutput()).decode('utf-8', 'ignore')
        for line in data.splitlines():
            self._append_log(line)

    def _read_build_stderr(self):
        data = bytes(self.build_process.readAllStandardError()).decode('utf-8', 'ignore')
        for line in data.splitlines():
            self._append_log(f"[ERR] {line}")

    def _on_build_finished(self, code: int, _status):
        self.progress.setVisible(False)
        self._set_building_ui_state(False)
        if code == 0:
            self.status.showMessage('编译成功')
            QMessageBox.information(self, 'Success', 'Build completed successfully!')
            self.save_config()
        else:
            self.status.showMessage('编译失败')
            QMessageBox.critical(self, 'Error', 'Build failed. 请查看日志。')

    def _on_build_error(self, _err):
        self.progress.setVisible(False)
        self._set_building_ui_state(False)
        self.status.showMessage('构建进程启动失败')
        QMessageBox.critical(self, 'Error', 'Failed to start build process.')

    def _set_building_ui_state(self, building: bool):
        # 在构建期间禁用部分控件
        if hasattr(self, 'act_build'):
            self.act_build.setEnabled(not building)
        if hasattr(self, 'act_stop'):
            self.act_stop.setEnabled(building)
        if hasattr(self, 'build_primary_btn'):
            self.build_primary_btn.setEnabled(not building)
        if hasattr(self, 'clean_secondary_btn'):
            self.clean_secondary_btn.setEnabled(not building)
        if hasattr(self, 'build_type_combo'):
            self.build_type_combo.setEnabled(not building)
        self.symlink_check.setEnabled(not building)
        self.workers_spin.setEnabled(not building)
        if hasattr(self, 'packages_table'):
            self.packages_table.setEnabled(not building)
        for cb in self.package_checkboxes.values():
            cb.setEnabled(not building)


    def closeEvent(self, event):
        self.save_config()
        super().closeEvent(event)

    def clean_workspace(self):
        if not self.workspace_root:
            QMessageBox.warning(self, 'Error', 'Please select workspace first!')
            return

        reply = QMessageBox.question(self, 'Confirm Clean',
                                     'This will clean both build and install directories while preserving specific files.\n'
                                     'Are you sure you want to continue?',
                                     QMessageBox.Yes | QMessageBox.No)

        if reply == QMessageBox.Yes:
            self.log_text.clear()
            build_dir = os.path.join(self.workspace_root, 'build')
            install_dir = os.path.join(self.workspace_root, 'install')

            if not (os.path.exists(build_dir) or os.path.exists(install_dir)):
                QMessageBox.warning(self, 'Error', 'Neither build nor install directory found!')
                return

            try:
                import shutil

                def remove_contents(directory):
                    for item in os.listdir(directory):
                        item_path = os.path.join(directory, item)

                        # 跳过特定目录
                        if any(skip in item_path for skip in ['.cache', '.idea']):
                            continue

                        # 如果是文件
                        if os.path.isfile(item_path):
                            # 跳过需要保留的文件
                            if item in ['COLCON_IGNORE', 'compile_commands.json', '.built_by']:
                                continue
                            try:
                                os.remove(item_path)
                            except OSError as e:
                                logging.warning(f"Failed to remove file {item_path}: {e}")

                        # 如果是目录
                        elif os.path.isdir(item_path):
                            try:
                                shutil.rmtree(item_path)
                            except OSError as e:
                                logging.warning(f"Failed to remove directory {item_path}: {e}")

                # 清理 build 目录
                if os.path.exists(build_dir):
                    remove_contents(build_dir)

                # 清理 install 目录
                if os.path.exists(install_dir):
                    remove_contents(install_dir)

                QMessageBox.information(self, 'Success',
                                        'Clean completed successfully!\n'
                                        'Both build and install directories have been cleaned.')

            except Exception as e:
                QMessageBox.critical(self, 'Error', f'Clean failed: {str(e)}')
                logging.error(f'Clean failed: {str(e)}')

    def _apply_search_filter(self, text: str):
        """根据输入文本过滤包列表（不区分大小写）。"""
        text = (text or '').strip().lower()
        if hasattr(self, 'packages_table'):
            for row in range(self.packages_table.rowCount()):
                name_item = self.packages_table.item(row, 1)
                name = name_item.text() if name_item else ''
                visible = (text in name.lower()) if text else True
                self.packages_table.setRowHidden(row, not visible)

    def show_dependency_graph(self):
        selected = [pkg for pkg, cb in self.package_checkboxes.items() if cb.isChecked()]
        
        # 使用新的对话框类
        dlg = DependencyGraphDialog(
            workspace_packages=self.package_checkboxes.keys(),
            all_deps_map=self.package_dependencies,
            selected_main=selected,
            parent=self
        )
        dlg.exec_()

    def _build_dependency_scene(self, nodes, edges, selected_set):
        """根据 nodes/edges 构建简单分层布局图，修复文字可见性并区分系统包。"""
        scene = DependencyGraphScene()
        scene.edges = [(s, d) for s, d in edges]  # 保存边信息
        scene.theme_name = self.theme_name  # 设置主题

        # 1. 计算层（拓扑层次布局）
        deps_map = {n: set() for n in nodes}
        for s, d in edges:
            deps_map[s].add(d)
        
        indeg = {n: 0 for n in nodes}
        for s in nodes:
            for d in deps_map[s]:
                indeg[d] += 1

        levels = []
        current = [n for n in nodes if indeg.get(n, 0) == 0]
        seen = set()
        while current:
            levels.append(current)
            next_level = []
            for u in current:
                seen.add(u)
                for v in deps_map.get(u, set()):
                    indeg[v] -= 1
                    if indeg[v] == 0:
                        next_level.append(v)
            current = next_level
        
        remain = [n for n in nodes if n not in seen]
        if remain:
            levels.append(remain)

        # 2. 布局参数
        X_SPACING = 240
        Y_SPACING = 80
        RECT_W = 160 # 稍微加宽以容纳长包名
        RECT_H = 36

        # 确定文字颜色（根据主题）
        if self.theme_name == 'dark':
            text_color = QColor(255, 255, 255)  # 深色主题用白色文字
            sys_node_color = QColor(60, 60, 60) # 系统包深灰色
        else:
            text_color = QColor(0, 0, 0)        # 浅色主题用黑色文字
            sys_node_color = QColor(220, 220, 220) # 系统包浅灰色

        pos = {}
        for i, layer in enumerate(levels):
            for j, n in enumerate(sorted(layer)):
                x = i * X_SPACING
                y = j * Y_SPACING
                pos[n] = QPointF(x, y)

        # 3. 绘制节点与文字
        for n, p in pos.items():
            rect = QRectF(p.x(), p.y(), RECT_W, RECT_H)
            
            # 区分：工作空间包 vs 系统包
            is_workspace = n in self.package_checkboxes
            
            # 创建节点项
            node_item = ClickableNodeItem(rect, n, n in selected_set, self.theme_name)
            
            # 如果是系统包，修改底色
            if not is_workspace:
                node_item.setBrush(QBrush(sys_node_color))
            
            scene.addItem(node_item)
            scene.node_items[n] = node_item

            # --- 修复文字显示的关键部分 ---
            text_item = QGraphicsTextItem(n, node_item)
            text_item.setDefaultTextColor(text_color)  # 显式设置文字颜色
            
            # 设置字体
            font = QFont('Sans', 9)
            if is_workspace:
                font.setBold(True) # 工作空间包加粗
            text_item.setFont(font)
            
            # 设置层级，确保在矩形上方
            text_item.setZValue(10)
            
            # 居中对齐文字
            t_rect = text_item.boundingRect()
            text_item.setPos(
                rect.x() + (RECT_W - t_rect.width()) / 2,
                rect.y() + (RECT_H - t_rect.height()) / 2
            )
            node_item.text_item = text_item

        # 4. 绘制边（连线与箭头）
        edge_color = QColor(136, 192, 208) if self.theme_name == 'dark' else QColor(100, 100, 100)
        edge_pen = QPen(edge_color)
        edge_pen.setWidth(1)
        
        for s, d in edges:
            if s not in scene.node_items or d not in scene.node_items:
                continue
            
            rs = scene.node_items[s].rect()
            rd = scene.node_items[d].rect()
            
            # 线条起点为左侧节点右边缘，终点为右侧节点左边缘
            start = QPointF(rs.right(), rs.center().y())
            end = QPointF(rd.left(), rd.center().y())
            
            line_item = scene.addLine(start.x(), start.y(), end.x(), end.y(), edge_pen)

            # 绘制箭头
            arrow_item = None
            try:
                dx = end.x() - start.x()
                dy = end.y() - start.y()
                length = max((dx*dx + dy*dy) ** 0.5, 1.0)
                ux, uy = dx/length, dy/length
                arrow_size = 8
                
                p1 = end
                p2 = QPointF(end.x() - ux*arrow_size - uy*arrow_size/2, 
                             end.y() - uy*arrow_size + ux*arrow_size/2)
                p3 = QPointF(end.x() - ux*arrow_size + uy*arrow_size/2, 
                             end.y() - uy*arrow_size - ux*arrow_size/2)
                
                poly = QPolygonF([p1, p2, p3])
                arrow_item = scene.addPolygon(poly, edge_pen, QBrush(edge_color))
                arrow_item.setZValue(5)
            except Exception:
                pass
            
            scene.edge_items.append((line_item, arrow_item, s, d))

        # 5. 设置视图边界
        scene.setSceneRect(scene.itemsBoundingRect().adjusted(-50, -50, 100, 100))
        return scene

    def on_package_checkbox_changed(self, package_name, state):
        """处理包选择状态改变"""
        if self.package_checkboxes[package_name].isChecked():
            # 如果选中了一个包，递归选中其所有依赖
            self.select_dependencies(package_name)
        else:
            # 如果取消选中一个包，递归取消选中依赖它的包
            self.deselect_dependent_packages(package_name)

    def select_dependencies(self, package_name, visited=None):
        """递归选中所有依赖的包"""
        if visited is None:
            visited = set()

        if package_name in visited:
            return
        visited.add(package_name)

        # 选中当前包
        if package_name in self.package_checkboxes:
            self.package_checkboxes[package_name].setChecked(True)

        # 递归选中所有依赖
        for dep in self.package_dependencies.get(package_name, set()):
            self.select_dependencies(dep, visited)

    def deselect_dependent_packages(self, package_name, visited=None):
        """递归取消选中依赖此包的包"""
        if visited is None:
            visited = set()

        if package_name in visited:
            return
        visited.add(package_name)

        # 取消选中依赖此包的所有包
        for dep in self.reverse_dependencies.get(package_name, set()):
            if dep in self.package_checkboxes:
                self.package_checkboxes[dep].setChecked(False)
                self.deselect_dependent_packages(dep, visited)
    

    def open_launch_editor(self, package_path):
        launch_dir = os.path.join(package_path, 'launch')
        if not os.path.exists(launch_dir):
            return

        # 假设用户选了某个文件
        editor = LaunchEditorDialog(package_path, self)
        editor.exec_()
    
    def locate_and_edit_launch(self, package_name):
        """定位 Launch 文件并弹出编辑器"""
        if not self.workspace_root: return
        
        # 1. 找到该包的物理路径
        src_dir = os.path.join(self.workspace_root, 'src')
        pkg_path = None
        for root, dirs, files in os.walk(src_dir):
            if 'package.xml' in files:
                if self.get_package_name_from_xml(os.path.join(root, 'package.xml')) == package_name:
                    pkg_path = root
                    break
        
        if not pkg_path:
            QMessageBox.warning(self, "错误", "找不到功能包源码路径")
            return

        # 2. 查找 launch 文件夹
        launch_dir = os.path.join(pkg_path, 'launch')
        if not os.path.exists(launch_dir):
            QMessageBox.information(self, "提示", f"该包中没有 launch 文件夹\n路径: {launch_dir}")
            return

        # 3. 列出所有可用的 launch 文件
        launch_files = [f for f in os.listdir(launch_dir) if f.endswith(('.py', '.xml', '.yaml'))]
        if not launch_files:
            QMessageBox.information(self, "提示", "launch 文件夹内没有支持的文件 (.py/.xml)")
            return

        # 4. 如果有多个文件，弹窗让用户选一个，如果只有一个直接打开
        selected_file = None
        if len(launch_files) == 1:
            selected_file = launch_files[0]
        else:
            item, ok = QInputDialog.getItem(self, "选择 Launch 文件", 
                                            "请选择要编辑的文件:", launch_files, 0, False)
            if ok and item:
                selected_file = item
        
        if selected_file:
            full_path = os.path.join(launch_dir, selected_file)
            # 5. 调用你之前定义的 LaunchEditorDialog
            dialog = LaunchEditorDialog(full_path, self)
            dialog.exec_()

    def show_package_context_menu(self, pos):
        """修复后的右键菜单：区分编辑和删除"""
        item = self.packages_table.itemAt(pos)
        if not item:
            return
        
        row = item.row()
        # 获取包名（假设在第1列）
        package_name = self.packages_table.item(row, 1).text()
        
        menu = QMenu()
        # 创建明确的 Action 对象
        edit_launch_act = menu.addAction(f"编辑 {package_name} 的 Launch")
        delete_pkg_act = menu.addAction(f"删除功能包: {package_name}")
        
        # 执行菜单并获取被点击的 action
        action = menu.exec_(self.packages_table.viewport().mapToGlobal(pos))
        
        if action == edit_launch_act:
            self.locate_and_edit_launch(package_name)
        elif action == delete_pkg_act:
            self.confirm_and_delete_package(package_name)

    def show_package_details(self, package_name):
        """显示包的详细信息对话框"""
        if not self.workspace_root:
            return
            
        # 查找包路径
        src_dir = os.path.join(self.workspace_root, 'src')
        package_path = None
        
        for root, dirs, files in os.walk(src_dir):
            if 'package.xml' in files:
                package_xml_path = os.path.join(root, 'package.xml')
                found_name = self.get_package_name_from_xml(package_xml_path)
                if found_name == package_name:
                    package_path = root
                    break
        
        if not package_path:
            QMessageBox.warning(self, '错误', f'找不到包 {package_name} 的路径')
            return
            
        # 计算详细的大小信息
        details = self.get_package_detailed_info(package_path)
        
        # 创建详细信息对话框
        dialog = QDialog(self)
        dialog.setWindowTitle(f'包详细信息 - {package_name}')
        dialog.resize(600, 400)
        
        layout = QVBoxLayout(dialog)
        
        # 基本信息
        info_text = QTextEdit()
        info_text.setReadOnly(True)
        
        info_content = f"""包名: {package_name}
路径: {package_path}
总大小: {self.format_size(details['total_size'])}

文件统计:
- 总文件数: {details['file_count']}
- 普通文件: {details['regular_files']} ({self.format_size(details['regular_size'])})
- 符号链接: {details['symlinks']} ({self.format_size(details['symlink_size'])})
- 跳过的文件: {details['skipped_files']}

目录统计:
- 总目录数: {details['dir_count']}
- 跳过的目录: {details['skipped_dirs']}

大文件 (>100KB):
"""
        
        for file_info in details['large_files']:
            info_content += f"- {file_info['name']}: {self.format_size(file_info['size'])}\n"
            
        info_text.setPlainText(info_content)
        layout.addWidget(info_text)
        
        # 关闭按钮
        close_btn = QPushButton('关闭')
        close_btn.clicked.connect(dialog.close)
        layout.addWidget(close_btn)
        
        dialog.exec_()

    def get_package_detailed_info(self, package_path):
        """获取包的详细信息"""
        details = {
            'total_size': 0,
            'file_count': 0,
            'regular_files': 0,
            'regular_size': 0,
            'symlinks': 0,
            'symlink_size': 0,
            'skipped_files': 0,
            'dir_count': 0,
            'skipped_dirs': 0,
            'large_files': []
        }
        
        try:
            seen_inodes = set()
            
            for dirpath, dirnames, filenames in os.walk(package_path):
                details['dir_count'] += 1
                
                # 跳过一些常见的大型缓存目录
                original_dirs = dirnames[:]
                dirnames[:] = [d for d in dirnames if d not in ['.git', '__pycache__', '.pytest_cache', 'build', '.vscode']]
                details['skipped_dirs'] += len(original_dirs) - len(dirnames)
                
                for filename in filenames:
                    filepath = os.path.join(dirpath, filename)
                    details['file_count'] += 1
                    
                    try:
                        # 获取文件状态
                        stat_info = os.lstat(filepath)
                        
                        # 检查是否是硬链接（避免重复计算）
                        inode = (stat_info.st_dev, stat_info.st_ino)
                        if inode in seen_inodes:
                            continue
                        seen_inodes.add(inode)
                        
                        if os.path.isfile(filepath) and not os.path.islink(filepath):
                            # 普通文件
                            details['regular_files'] += 1
                            details['regular_size'] += stat_info.st_size
                            details['total_size'] += stat_info.st_size
                            
                            # 记录大文件
                            if stat_info.st_size > 100 * 1024:  # 大于100KB
                                relative_path = os.path.relpath(filepath, package_path)
                                details['large_files'].append({
                                    'name': relative_path,
                                    'size': stat_info.st_size
                                })
                                
                        elif os.path.islink(filepath):
                            # 符号链接
                            details['symlinks'] += 1
                            link_size = len(os.readlink(filepath))
                            details['symlink_size'] += link_size
                            details['total_size'] += link_size
                            
                    except (OSError, IOError):
                        details['skipped_files'] += 1
                        continue
                        
            # 按大小排序大文件列表
            details['large_files'].sort(key=lambda x: x['size'], reverse=True)
            # 只保留前10个最大的文件
            details['large_files'] = details['large_files'][:10]
            
        except Exception as e:
            print(f"Error getting package details: {e}")
            
        return details
