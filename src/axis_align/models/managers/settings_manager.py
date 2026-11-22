import os
import json
from collections import OrderedDict
from pathlib import Path
from typing import Dict, Any


class SettingsManager:
    """Менеджер для безопасного управления глобальными настройками среды модуля AccAxisAlign."""

    def __init__(self, parent=None):
        if os.name == "nt":
            base_app_data = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
        else:
            env_xdg = os.environ.get("XDG_CONFIG_HOME")
            base_app_data = Path(env_xdg) if env_xdg else Path.home() / ".config"

        self.root_module_dir = base_app_data / "RssCalibrationSettings"
        try:
            self.root_module_dir.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass

        self.app_settings_path = self.root_module_dir / "AppSettings.json"
        self.calibration_settings_path = self.root_module_dir / "AccCalibrationSettings.json"
        self.default_save_dir = base_app_data / "RssCalibrationFiles"

        self.current_lang = "Russian"
        self.save_result_dir = self.default_save_dir
        self.load_calib_dir = self.default_save_dir

        self.norm_value = 1000.0
        self.calibration_file_path = Path("")

        self.ensure_default_files()
        self.load_settings()

    def validate_environment(self) -> bool:
        return self.app_settings_path.is_file() and self.app_settings_path.stat().st_size > 0

    def load_settings(self, parent=None) -> None:
        if not self.app_settings_path.is_file():
            return
        try:
            with open(self.app_settings_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            self.current_lang = data.get("Language", "Russian")
            self.save_result_dir = Path(
                data.get(
                    "Acc Axis Align Calibration Result Folder",
                    data.get("Calibration result folder", str(self.default_save_dir)),
                )
            ).resolve()
            self.load_calib_dir = Path(
                data.get(
                    "Acc Calibration Result Folder",
                    data.get("Calibration result folder", str(self.default_save_dir)),
                )
            ).resolve()

            raw_path = data.get("Last Calibration File Path", "")
            self.calibration_file_path = (
                Path(raw_path).resolve() if raw_path and Path(raw_path).is_file() else Path("")
            )

            if self.calibration_settings_path.is_file():
                try:
                    with open(self.calibration_settings_path, "r", encoding="utf-8") as cal_f:
                        cal_data = json.load(cal_f)
                        self.norm_value = float(cal_data.get("Norm Value", 1000.0))
                except Exception:
                    self.norm_value = 1000.0
            else:
                self.norm_value = 1000.0

            if self.save_result_dir.is_absolute():
                self.save_result_dir.mkdir(parents=True, exist_ok=True)
            if self.load_calib_dir.is_absolute():
                self.load_calib_dir.mkdir(parents=True, exist_ok=True)

        except Exception as e:
            self.calibration_file_path = Path("")
            print(f"[Настройки] Ошибка при парсинге AppSettings.json: {e}")

    def save_setting(self, key: str, value: Any, parent=None) -> None:
        try:
            data = {}
            if self.app_settings_path.is_file():
                with open(self.app_settings_path, "r", encoding="utf-8") as f:
                    data = json.load(f)

            data[key] = str(value) if isinstance(value, Path) else value

            tmp_path = self.app_settings_path.with_suffix(".json.tmp")
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            tmp_path.replace(self.app_settings_path)
        except Exception:
            pass

    def save_all_settings(self, lang: str, save_folder: str, load_folder: str) -> None:
        try:
            data = {}
            if self.app_settings_path.is_file():
                with open(self.app_settings_path, "r", encoding="utf-8") as f:
                    data = json.load(f)

            data["Language"] = lang
            data["Acc Axis Align Calibration Result Folder"] = str(save_folder)
            data["Acc Calibration Result Folder"] = str(load_folder)
            data["Last Calibration File Path"] = str(self.calibration_file_path)
            data["Calibration result folder"] = str(save_folder)

            self.current_lang = lang
            self.save_result_dir = Path(save_folder)
            self.load_calib_dir = Path(load_folder)

            tmp_path = self.app_settings_path.with_suffix(".json.tmp")
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            tmp_path.replace(self.app_settings_path)
        except Exception:
            pass

    def ensure_default_files(self) -> None:
        try:
            self.root_module_dir.mkdir(parents=True, exist_ok=True)
            self.default_save_dir.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass

        if not self.app_settings_path.is_file() or self.app_settings_path.stat().st_size == 0:
            default_settings = {
                "Language": "Russian",
                "Calibration result folder": str(self.default_save_dir),
                "Acc Axis Align Calibration Result Folder": str(self.default_save_dir),
                "Acc Calibration Result Folder": str(self.default_save_dir),
                "Last Calibration File Path": "",
            }
            try:
                with open(self.app_settings_path, "w", encoding="utf-8") as f:
                    json.dump(default_settings, f, indent=4, ensure_ascii=False)
            except Exception:
                pass

        if not self.calibration_settings_path.is_file() or self.calibration_settings_path.stat().st_size == 0:
            ordered_algo = OrderedDict()
            ordered_algo["Norm Value"] = 1000.0
            ordered_algo["sampling_rate"] = 100.0
            ordered_algo["active_filter"] = "MedianFilter"
            ordered_algo["description"] = (
                "Рабочая конфигурация обработки сигналов акселерометра и калибровочных констант."
            )
            ordered_algo["measurement_ranges"] = {
                "X": {"min": -1000, "max": 1000},
                "Y": {"min": -1000, "max": 1000},
                "Z": {"min": -1000, "max": 1000},
            }
            ordered_algo["filters"] = {
                "MedianFilter": {"window_length": 99},
                "MovingAverageFilter": {"window_length": 1000},
                "SavGolFilter": {
                    "auto_window": False,
                    "energy_threshold": 0.95,
                    "polyorder": 3,
                    "window_length": 751,
                    "mode": "mirror",
                },
            }
            try:
                with open(self.calibration_settings_path, "w", encoding="utf-8") as f:
                    json.dump(ordered_algo, f, indent=4, ensure_ascii=False)
            except Exception:
                pass
