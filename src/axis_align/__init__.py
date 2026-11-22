import gc
from pathlib import Path
from typing import Optional, Dict, Any
from PyQt6.QtCore import QTranslator
from PyQt6.QtWidgets import QApplication, QWidget

from axis_align.controllers.calibration_controller import CalibrationController

__all__ = ["start_interactive_calibration", "open_settings_window"]


def _install_qt_translator(app: Optional[QApplication], lang: str) -> Optional[QTranslator]:
    if app is None:
        return None
    qm_name = "qtbase_ru.qm" if lang == "Russian" else "qtbase_en.qm"
    qm_path = Path(__file__).resolve().parent / "resources" / qm_name
    if not qm_path.is_file():
        return None

    translator = QTranslator(app)
    if translator.load(str(qm_path)):
        app.installTranslator(translator)
        return translator
    return None


def start_interactive_calibration(
    data_dict: Dict[str, Any], project_root: Optional[str] = None, parent_window: Optional[QWidget] = None
) -> None:
    """Публичная точка входа хост-приложения для запуска выравнивания осей."""
    app = QApplication.instance()
    controller: Optional[CalibrationController] = None
    translator: Optional[QTranslator] = None

    try:
        controller = CalibrationController(project_root=project_root, parent_window=parent_window)
        translator = _install_qt_translator(app, controller.settings_manager.current_lang)

        if controller.handle_startup_session(force_settings=False):
            if app:
                app.processEvents()
            controller.run_full_cycle(data_dict)
    except RuntimeError as e:
        print(f"[Выравнивание осей] Выполнение прервано: {e}")
    finally:
        if app is not None and translator is not None:
            try:
                app.removeTranslator(translator)
            except Exception:
                pass
            translator = None

        if controller is not None:
            controller.shutdown_session()
            del controller

        if app is not None:
            app.processEvents()
        gc.collect()


def open_settings_window(
    project_root: Optional[str] = None, parent_window: Optional[QWidget] = None
) -> None:
    """Публичная точка входа для настройки глобальных параметров среды."""
    app = QApplication.instance()
    controller: Optional[CalibrationController] = None
    translator: Optional[QTranslator] = None

    try:
        controller = CalibrationController(project_root=project_root, parent_window=parent_window)
        translator = _install_qt_translator(app, controller.settings_manager.current_lang)
        controller.show_settings_dialog()
    except RuntimeError as e:
        print(f"[Выравнивание осей] Ошибка при работе с настройками: {e}")
    finally:
        if app is not None and translator is not None:
            try:
                app.removeTranslator(translator)
            except Exception:
                pass
            translator = None

        if controller is not None:
            controller.shutdown_session()
            del controller

        if app is not None:
            app.processEvents()
        gc.collect()
