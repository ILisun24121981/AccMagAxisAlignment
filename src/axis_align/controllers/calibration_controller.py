# src/axis_align/controllers/calibration_controller.py — Часть 1 из 3
import os
from pathlib import Path
from typing import Dict, Any, Optional
import numpy as np

from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox, QWidget

from axis_align.models.managers.settings_manager import SettingsManager
from axis_align.models.managers.calibration_file_manager import CalibrationFileManager
from axis_align.models.managers.calibration_session_manager import CalibrationSessionManager
from axis_align.models.aligner import AccAligner
from axis_align.controllers.session_workflow_controller import SessionWorkflowController

from axis_align.views.logic.plot_view import AlignmentPlotView
from axis_align.views.logic.manual_matrix_dialog import ManualMatrixInputDialog


class CalibrationController:
    """Центральный контроллер-дирижер модуля выравнивания осей (acc: 3 этапа, mag: 2 этапа)."""

    def __init__(self, project_root: Optional[str] = None, parent_window: Optional[QWidget] = None):
        self.base_dir = Path(project_root) if project_root else Path(os.getcwd())
        self._parent_window = parent_window

        self.settings_manager = SettingsManager(parent=self._parent_window)
        self.file_manager = CalibrationFileManager()
        self.session_manager = CalibrationSessionManager(self.settings_manager, self.file_manager)
        self.workflow_controller = SessionWorkflowController(
            self.settings_manager, self.file_manager, self.session_manager
        )
        self.aligner = AccAligner()

        self.view: Optional[AlignmentPlotView] = None
        self._last_alignment_results: Optional[Dict[str, Any]] = None
        self._sensor_type: str = "acc"
        self._ui_step: str = "filter"
        self._unapply_done: bool = False
        self._preloaded_session_path: Optional[Path] = None
        self._preloaded_session_data: Optional[Dict[str, Any]] = None

    def handle_startup_session(self, force_settings: bool = False) -> bool:
        """Инициализирует окружение."""
        if not self.settings_manager.validate_environment() or force_settings:
            self.show_settings_dialog()
            if force_settings:
                return False
        return True

    def show_settings_dialog(self) -> None:
        """Отображает глобальное окно конфигурации параметров среды."""
        active_win = self._parent_window or QApplication.activeWindow()
        self.workflow_controller.show_settings_dialog(parent=active_win)

    def _load_session_coefficients(self, target_path: Path, session_data: Dict[str, Any]) -> None:
        """Извлекает матрицу, смещения и норму из JSON-сессии, сохраняет в модель и выводит в лог."""
        is_ru = self.settings_manager.current_lang == "Russian"
        section_key = self._sensor_type

        calib_block = session_data.get(section_key, {}).get("calibration", {})
        result_block = calib_block.get("Result", {})
        matrix = result_block.get("matrix")
        offsets = result_block.get("offsets")

        if matrix is None or offsets is None:
            raise ValueError(
                f"В секции '{section_key}->calibration->Result' отсутствуют поля 'matrix' или 'offsets'."
            )

        norm_val = calib_block.get("norm_value_at_calibration")
        norm_suffix_ru = ""
        norm_suffix_en = ""
        if norm_val is not None:
            unit_ru = "мкТл" if section_key == "mag" else "мГ"
            unit_en = "uT" if section_key == "mag" else "mG"
            norm_label = "H_norm" if section_key == "mag" else "G_norm"
            norm_suffix_ru = f" ({norm_label} = {float(norm_val):.3f} {unit_ru})"
            norm_suffix_en = f" ({norm_label} = {float(norm_val):.3f} {unit_en})"

        self.aligner.sync_snq_coefficients(matrix, offsets)
        if self.view:
            mat_arr = np.asarray(matrix, dtype=float)
            off_arr = np.asarray(offsets, dtype=float)
            off_str = "[" + ", ".join(f"{val:.4f}" for val in off_arr) + "]"

            if is_ru:
                msg = (
                    f"Файл сессии привязан ({target_path.name}). Коэффициенты базовой калибровки загружены{norm_suffix_ru}.\n"
                    f"  • Матрица калибровки (calibration_matrix):\n{self._format_matrix_lines(mat_arr)}\n"
                    f"  • Вектор смещений (calibration_offset): {off_str}"
                )
            else:
                msg = (
                    f"Session file linked ({target_path.name}). Baseline calibration coefficients loaded{norm_suffix_en}.\n"
                    f"  • Calibration matrix (calibration_matrix):\n{self._format_matrix_lines(mat_arr)}\n"
                    f"  • Offset vector (calibration_offset): {off_str}"
                )

            self.view.append_log(msg)
            dev_num = session_data.get("fileInfo", {}).get("device_number", "unknown")
            self.view.display_session_header(device_number=dev_num, file_path=target_path)

    def run_full_cycle(
        self,
        x: np.ndarray,
        y: np.ndarray,
        z: np.ndarray,
        f: Optional[np.ndarray] = None,
    ) -> bool:
        """Инициализирует буферы данных, проверяет файл из настроек и запускает цикл модуля."""
        self._sensor_type = "acc" if f is not None else "mag"
        self.session_manager.set_sensor_type(self._sensor_type)
        self.workflow_controller.set_sensor_type(self._sensor_type)

        self.aligner.set_data(x=x, y=y, z=z, filter_axis=f)
        self._last_alignment_results = None
        self._unapply_done = False
        self._preloaded_session_path = None
        self._preloaded_session_data = None

        active_win = self._parent_window or QApplication.activeWindow()

        startup_path, startup_data = self.workflow_controller.resolve_startup_session(parent=active_win)
        if startup_path == "closed_by_x":
            return False
        if isinstance(startup_path, Path) and startup_data is not None:
            self._preloaded_session_path = startup_path
            self._preloaded_session_data = startup_data

        self.view = AlignmentPlotView(sensor_type=self._sensor_type, parent=active_win)
        self.view.setup_ui(lang=self.settings_manager.current_lang, sensor_type=self._sensor_type)

        self.view.on_gyro_fix_callback = self.handle_gyro_fix
        self.view.on_finish_step1_callback = self.handle_finish_stage1
        self.view.on_unapply_callback = self.handle_unapply_coefficients
        self.view.on_load_matrix_callback = self.handle_load_calibration_matrix
        self.view.on_execute_callback = self.handle_execute_alignment
        self.view.on_save_callback = self.handle_save_results
        self.view.on_back_callback = self.handle_back

        if self._sensor_type == "acc":
            self._enter_filter_stage()
        else:
            self.aligner.restore_raw_buffers()
            self._log_loaded_points()
            if self._preloaded_session_path and self._preloaded_session_data:
                try:
                    self._load_session_coefficients(self._preloaded_session_path, self._preloaded_session_data)
                    self.aligner.transform_buffer_with_snq()
                except Exception as e:
                    self.view.append_error(f"Ошибка разбора структуры файла: {e}")
            self._enter_align_stage()

        res = self.view.exec()
        return bool(res)
# src/axis_align/controllers/calibration_controller.py — Часть 2 из 3
    def _log_loaded_points(self) -> None:
        if not self.view:
            return
        total_points = len(self.aligner.sensor_data) if self.aligner.sensor_data is not None else 0
        is_ru = self.settings_manager.current_lang == "Russian"
        self.view.append_log(
            f"Загружено {total_points} точек" if is_ru else f"Loaded {total_points} points"
        )

    def _enter_filter_stage(self) -> None:
        if not self.view or self.aligner.filter_axis_data is None:
            return
        self._ui_step = "filter"
        self._unapply_done = False
        self.aligner.restore_raw_buffers()
        self._log_loaded_points()
        self.view.set_filter_stage_ui()
        if self._preloaded_session_path and self._preloaded_session_data:
            try:
                self._load_session_coefficients(self._preloaded_session_path, self._preloaded_session_data)
            except Exception as e:
                self.view.append_error(f"Ошибка разбора структуры файла: {e}")
        self.view.display_gyro_plot(self.aligner.filter_axis_data)

    def _enter_align_stage(self) -> None:
        if not self.view or self.aligner.sensor_data is None:
            return
        self._ui_step = "align"
        self._last_alignment_results = None
        self.view.set_align_stage_ui(show_unapply=not self._unapply_done)
        self.view.display_calibration_plots(step1_data=self.aligner.sensor_data)

    def handle_unapply_coefficients(self) -> None:
        """
        Слот-коллбек: Исключение ошибочно применённых при сборе данных калибровок.
        Снимает старую матрицу из исходных точек и заново применяет базовую калибровку из сессии.
        """
        if not self.view:
            return
        is_ru = self.settings_manager.current_lang == "Russian"
        w_title = "Внимание" if is_ru else "Warning"
        w_text = (
            "Данный шаг выполняется, только если данные были собраны с примененными "
            "по ошибке калибровочными коэффициентами.\n\nХотите продолжить?"
            if is_ru
            else "This step is performed only if the data was collected with erroneously "
            "applied calibration coefficients.\n\nDo you want to continue?"
        )

        reply = QMessageBox.question(
            self.view,
            w_title,
            w_text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        dialog = ManualMatrixInputDialog(lang=self.settings_manager.current_lang, parent=self.view)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                if self.aligner.pre_snq_data is not None:
                    self.aligner.sensor_data = self.aligner.pre_snq_data.copy()
                    self.aligner.pre_snq_data = None

                self.aligner.remove_erroneous_coefficients(dialog.offset_data, dialog.matrix_data)
                if self._preloaded_session_path and self._preloaded_session_data:
                    self.aligner.transform_buffer_with_snq()

                self._unapply_done = True
                self.view.append_log(
                    "Старые коэффициенты исключены из буфера."
                    if is_ru
                    else "Old coefficients removed from buffer."
                )
                self.view.display_calibration_plots(step1_data=self.aligner.sensor_data)
                self.view.remove_unapply_btn()
            except Exception as e:
                self.view.append_error(str(e))

    def handle_gyro_fix(self) -> None:
        """Слот-коллбек: Расчет границ шума гироскопа на выделенном интервале."""
        if not self.view:
            return
        start_idx, end_idx = self.view.selected_range
        try:
            g_min, g_max = self.aligner.estimate_gyro_noise(start_idx, end_idx)
            self.view.set_gyro_limits_text(g_min, g_max)
            msg = (
                f"Шум зафиксирован. Границы покоя: [{g_min:.4f} : {g_max:.4f}]"
                if self.settings_manager.current_lang == "Russian"
                else f"Gyro noise fixed. Static limits: [{g_min:.4f} : {g_max:.4f}]"
            )
            self.view.append_log(msg)
            self.view.show_finish1_btn(True)
        except Exception as e:
            self.view.append_error(f"Error: {e}")

    def handle_finish_stage1(self) -> None:
        """Слот-коллбек: Фильтрация динамических точек движения и переход к выравниванию."""
        if not self.view:
            return
        try:
            remaining_points = self.aligner.filter_buffer_by_gyro()
            msg = (
                f"Успешно отфильтровано. Статических точек в буфере: {remaining_points}"
                if self.settings_manager.current_lang == "Russian"
                else f"Filtration complete. Static points remaining: {remaining_points}"
            )
            self.view.append_log(msg)

            if self._preloaded_session_path and self._preloaded_session_data:
                if self.aligner.snq_matrix is None or self.aligner.snq_offset is None:
                    self._load_session_coefficients(self._preloaded_session_path, self._preloaded_session_data)
                self.aligner.transform_buffer_with_snq()
            self._enter_align_stage()
        except Exception as e:
            self.view.append_error(f"Error: {e}")
# src/axis_align/controllers/calibration_controller.py — Часть 3 из 3
    def handle_load_calibration_matrix(self) -> None:
        """Слот-коллбек: Интерактивный выбор и валидация файла калибровочной сессии прибора."""
        if not self.view:
            return
        is_ru = self.settings_manager.current_lang == "Russian"

        try:
            target_path, session_data = self.workflow_controller.select_and_verify_session(parent=self.view)

            if target_path == "closed_by_x":
                print("[Модуль] Окно предупреждения закрыто через 'X'/Esc. Прерывание транзакции.")
                self.view.reject()
                return

            if not isinstance(target_path, Path) or not session_data:
                self.view.append_error(
                    "Выбор файла отменен: файл не соответствует технологической цепочке."
                    if is_ru
                    else "File selection canceled: file does not match workflow."
                )
                return

            self._preloaded_session_path = target_path
            self._preloaded_session_data = session_data
            self._load_session_coefficients(target_path, session_data)

            if self._ui_step != "filter":
                if self.aligner.pre_snq_data is not None:
                    self.aligner.sensor_data = self.aligner.pre_snq_data.copy()
                    self.aligner.pre_snq_data = None
                self.aligner.transform_buffer_with_snq()
                self._enter_align_stage()

        except Exception as e:
            self.view.append_error(f"Ошибка разбора структуры файла: {e}")

    @staticmethod
    def _format_matrix_lines(mat: np.ndarray) -> str:
        """Форматирует матрицу 3x3 для читаемого вывода в лог."""
        rows = []
        for row in mat:
            rows.append("    [" + ", ".join(f"{val:10.6f}" for val in row) + "]")
        return "\n".join(rows)

    def handle_execute_alignment(self) -> None:
        """Слот-коллбек: Выполнение выравнивания осей и вывод графиков 'После' и метрик в лог."""
        if not self.view:
            return
        try:
            self._last_alignment_results = self.aligner.run_alignment()
            self._ui_step = "save"

            self.view.set_save_stage_ui()
            self.view.display_calibration_plots(
                step1_data=self._last_alignment_results["step1_data"],
                corrected_data=self._last_alignment_results["corrected_data"],
                mask=self._last_alignment_results["sigma_mask"],
            )

            m = self._last_alignment_results["metrics"]
            angles = self._last_alignment_results["angles_deg"]
            x_span_before = m["x_max_before"] - m["x_min_before"]
            x_span_after = m["x_max_after"] - m["x_min_after"]
            yz_span_before = m["macro_max_before"] - m["macro_min_before"]
            yz_span_after = m["macro_max_after"] - m["macro_min_after"]

            rot_mat = np.asarray(self._last_alignment_results["rotation_matrix"])
            fin_mat = np.asarray(self._last_alignment_results["final_matrix"])
            fin_off = np.asarray(self._last_alignment_results["final_offset"])

            off_str = "[" + ", ".join(f"{val:.4f}" for val in fin_off) + "]"

            log_metrics = (
                f"Выравнивание осей завершено.\n"
                f"  • Угол поворота: {angles['total_deg']:.3f}° "
                f"(по оси Y: {angles['angle_y_deg']:+.3f}°, по оси Z: {angles['angle_z_deg']:+.3f}°)\n"
                f"  • Разброс X (до/после): "
                f"[{m['x_min_before']:.2f} : {m['x_max_before']:.2f}] = [{x_span_before:.2f}] -> "
                f"[{m['x_min_after']:.2f} : {m['x_max_after']:.2f}] = [{x_span_after:.2f}]\n"
                f"  • Разброс YZ (до/после): "
                f"[{m['macro_min_before']:.2f} : {m['macro_max_before']:.2f}] = [{yz_span_before:.2f}] -> "
                f"[{m['macro_min_after']:.2f} : {m['macro_max_after']:.2f}] = [{yz_span_after:.2f}]\n"
                f"  • Матрица поворота (rotation_matrix):\n{self._format_matrix_lines(rot_mat)}\n"
                f"  • Суммарная матрица (final_matrix):\n{self._format_matrix_lines(fin_mat)}\n"
                f"  • Вектор смещений (final_offset): {off_str}"
            )
            self.view.append_log(log_metrics)
        except Exception as e:
            self.view.append_error(f"Math Error: {e}")

    def handle_back(self) -> None:
        """Слот-коллбек: Возврат на предыдущий этап согласно схеме навигации."""
        if self._ui_step == "align":
            if self._sensor_type == "acc":
                self._enter_filter_stage()
        elif self._ui_step == "save":
            self._enter_align_stage()

    def handle_save_results(self) -> None:
        """Слот-коллбек: Автоматическое сохранение финальной матрицы и углов поворота в сессию."""
        if not self._last_alignment_results:
            return

        try:
            matrix = self._last_alignment_results["final_matrix"].tolist()
            offsets = self._last_alignment_results["final_offset"].tolist()
            rotation_matrix = self._last_alignment_results["rotation_matrix"].tolist()
            angles_deg = self._last_alignment_results.get("angles_deg")

            saved_path = self.session_manager.save_final_alignment(
                matrix=matrix,
                offsets=offsets,
                rotation_matrix=rotation_matrix,
                angles_deg=angles_deg,
                parent=self.view,
            )
            if not saved_path:
                raise ValueError("Не удалось сохранить результаты в файл калибровочной сессии.")

            if self.view:
                self.view.accept()
                self.view = None

            active_host_win = self._parent_window or QApplication.activeWindow()
            self.workflow_controller.show_save_success(filename=saved_path.name, parent=active_host_win)

            # Убрано, чтобы путь сохранялся после завершения:
            # self.settings_manager.save_setting("Last Calibration File Path", "", parent=active_host_win)
            # self.settings_manager.calibration_file_path = Path("")

        except Exception as e:
            if self.view:
                self.view.append_error(f"Save error: {e}")
            else:
                print(f"[Модуль] Критическая ошибка сохранения: {e}")

    def shutdown_session(self) -> None:
        """Безопасная каскадная деаллокация ресурсов."""
        if self.view:
            try:
                self.view.setParent(None)
            except RuntimeError:
                pass
            self.view = None

        if self.workflow_controller:
            self.workflow_controller.shutdown()
            self.workflow_controller = None

        if self.aligner:
            try:
                self.aligner.clear()
            except Exception:
                pass
            self.aligner = None

        self.settings_manager = None
        self.file_manager = None
        self.session_manager = None
        self._last_alignment_results = None
        self._preloaded_session_path = None
        self._preloaded_session_data = None
        print("✨ [Изоляция ОЗУ] Сессия выравнивания осей успешно деаллоцирована, утечки исключены.")
