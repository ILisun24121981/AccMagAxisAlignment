# src/axis_align/__init__.py — Часть 1 из 1
import gc
from typing import Optional
import numpy as np
from PyQt6.QtWidgets import QApplication, QWidget

from axis_align.controllers.calibration_controller import CalibrationController

__all__ = [
    "start_interactive_calibration",
    "open_settings_window",
]


def start_interactive_calibration(
    x: np.ndarray,
    y: np.ndarray,
    z: np.ndarray,
    f: Optional[np.ndarray] = None,
    project_root: Optional[str] = None,
    parent_window: Optional[QWidget] = None,
) -> bool:
    """Публичная точка входа для интерактивного выравнивания осей (acc при наличии f, mag при f=None)."""
    controller: Optional[CalibrationController] = None
    x_arr = np.asarray(x, dtype=float)
    y_arr = np.asarray(y, dtype=float)
    z_arr = np.asarray(z, dtype=float)
    f_arr = np.asarray(f, dtype=float) if f is not None else None

    try:
        controller = CalibrationController(
            project_root=project_root,
            parent_window=parent_window,
        )
        if not controller.handle_startup_session(force_settings=False):
            return False

        return controller.run_full_cycle(x=x_arr, y=y_arr, z=z_arr, f=f_arr)
    except RuntimeError as e:
        print(f"[Выравнивание осей] Выполнение прервано: {e}")
        return False
    finally:
        if controller is not None:
            controller.shutdown_session()
            del controller
        del x_arr, y_arr, z_arr, f_arr

        app = QApplication.instance()
        if app is not None:
            app.processEvents()
        gc.collect()


def open_settings_window(
    project_root: Optional[str] = None,
    parent_window: Optional[QWidget] = None,
) -> None:
    """Открывает окно глобальных настроек модуля из хоста."""
    controller: Optional[CalibrationController] = None
    try:
        controller = CalibrationController(
            project_root=project_root,
            parent_window=parent_window,
        )
        controller.show_settings_dialog()
    finally:
        if controller is not None:
            controller.shutdown_session()
            del controller

        app = QApplication.instance()
        if app is not None:
            app.processEvents()
        gc.collect()
