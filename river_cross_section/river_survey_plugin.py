# -*- coding: utf-8 -*-
import os

from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction

MENU = "&Thủy văn - Tài nguyên nước"


class RiverCrossSectionPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.plugin_dir = os.path.dirname(__file__)
        self.action = None
        self.dialog = None

    def initGui(self):  # noqa: N802
        icon = QIcon(os.path.join(self.plugin_dir, "icon.png"))
        self.action = QAction(icon, "Khảo sát Mặt cắt Sông (5 Bước)", self.iface.mainWindow())
        self.action.triggered.connect(self.run)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToVectorMenu(MENU, self.action)

    def unload(self):
        if self.action:
            self.iface.removePluginVectorMenu(MENU, self.action)
            self.iface.removeToolBarIcon(self.action)
        if self.dialog:
            self.dialog.cleanup()
            self.dialog.close()
            self.dialog.deleteLater()
            self.dialog = None

    def run(self):
        if not self.dialog:
            from .river_survey_dialog import RiverSurveyDialog
            self.dialog = RiverSurveyDialog(self.iface)
        self.dialog.load_line_layers()
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()
