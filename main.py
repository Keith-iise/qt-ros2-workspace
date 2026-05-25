#!/usr/bin/env python3
import os
from window_gui import WorkspaceManagerGUI
from PyQt5.QtWidgets import QApplication
from PyQt5.QtGui import QIcon
import sys


def main(args=None):

    app = QApplication(sys.argv)
    # 尝试设置一个通用图标主题，避免缺失主题的提示
    try:
        # 优先 Adwaita，不存在则退回 hicolor
        QIcon.setThemeName("Adwaita")
        if not QIcon.hasThemeIcon("folder"):
            QIcon.setThemeName("hicolor")
    except Exception:
        pass
    icon_path = "./icon.jpg"
    
    # Create and show GUI
    window = WorkspaceManagerGUI()
    window.setWindowIcon(QIcon(icon_path))
    window.show()


    # Run Qt event loop
    ret = app.exec_()


    sys.exit(ret)

if __name__ == '__main__':
    main()
