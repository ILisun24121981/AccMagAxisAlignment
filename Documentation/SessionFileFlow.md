# Жизненный цикл файла сессии выравнивания осей (`SessionFileFlow`)

Данный документ описывает все этапы выбора, валидации, модификации и финализации JSON-файла сессии калибровки прибора в модуле `axis_align` (для режимов **акселерометра** `acc` и **магнетометра** `mag`).

---

## 1. Блок-схема переходов и операций с файлом

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 1500}}}%%
flowchart TD
    Start([Запуск модуля<br/>start_interactive_calibration]) --> ModeCheck{Передан массив f?}

    ModeCheck -- "Да (4 массива)" --> AccMode["Режим Акселерометра (sensor = 'acc')<br/>Этап 1: Фильтрация вращения → Этап 2: Подготовка"]
    ModeCheck -- "Нет (3 массива)" --> MagMode["Режим Магнетометра (sensor = 'mag')<br/>Этап 1: Подготовка данных (без фильтрации)"]

    subgraph Stage1 [1. Выбор и привязка файла сессии]
        direction TB
        AccMode --> SelectBtn[Кнопка «Выбрать файл калибровки»]
        MagMode --> SelectBtn

        SelectBtn --> SelectForm["QFileDialog<br/>Выбор существующего .json сессии"]
        SelectForm -- "Open" --> ReadJson["Чтение .json<br/>CalibrationFileManager.read_json()"]
        SelectForm -- "Cancel / Esc" --> StayPrepare["Остаёмся на этапе подготовки данных"]
    end

    subgraph Stage2 [2. Проверка зависимости базовой калибровки и перезаписи]
        direction TB
        ReadJson --> IsBaseCompleted{"data[sensor]['calibration']['state']<br/>== 'Completed'?"}

        IsBaseCompleted -- Нет --> BlockedDlg["CalibrationBlockedDialog<br/>(Базовая калибровка acc/mag не выполнена)"]
        BlockedDlg -- "Сменить файл калибровки" --> SelectForm
        BlockedDlg -- "Закрыть" --> StayPrepare
        BlockedDlg -- "Крестик / Esc" --> Abort([Прерывание сессии])

        IsBaseCompleted -- Да --> IsAlignCompleted{"data[sensor]['axesAlignment']['state']<br/>== 'Completed'?"}

        IsAlignCompleted -- Да --> OverwriteWarn["QMessageBox.warning<br/>Перезаписать существующее выравнивание?"]
        OverwriteWarn -- "Нет" --> SelectForm2["QFileDialog<br/>Выбрать другой .json"]
        SelectForm2 -- "Open" --> ReadJson
        SelectForm2 -- "Cancel" --> StayPrepare

        OverwriteWarn -- "Да" --> BindFile["bind_session_file()<br/>Запись пути в AppSettings.json<br/>Применение базовой матрицы к буферу"]
        IsAlignCompleted -- Нет --> BindFile
    end

    subgraph Stage3 [3. Выполнение выравнивания и сохранение результата]
        direction TB
        BindFile --> AlignStage["Этап Выравнивания (Этап 3 acc / Этап 2 mag)<br/>Отображение номера прибора и ссылки на файл"]
        AlignStage -- "Кнопка «Выполнить»" --> SvdMath["AccAligner.run_alignment()<br/>Расчет SVD-ортогонализации и графиков 'После'"]
        SvdMath --> SaveStage["Этап Сохранения (Этап 4 acc / Этап 3 mag)"]

        SaveStage -- "Кнопка «Назад»" --> AlignStage
        SaveStage -- "Кнопка «Сохранить результат»" --> SaveFinal["<div style='white-space: nowrap; text-align: left;'><!--
                                                                    --><b>ФИНАЛИЗАЦИЯ СЕССИИ</b><br/><!--
                                                                    -->save_final_alignment()<br/><!--
                                                                    -->data[sensor]['axesAlignment'].state = 'Completed'<br/><!--
                                                                    -->Запись offsets, matrix, rotation_matrix<br/><!--
                                                                    -->Обновление fileInfo.change_TimeStamp<br/><!--
                                                                    -->Очистка Last Calibration File Path в AppSettings<!--
                                                                --></div>"]

        SaveFinal --> MetaCheck{"count_completed_states()<br/>>= required_Calibrations_Number?"}
        MetaCheck -- Да --> MarkFull["fileInfo.state = 'Completed'"]
        MarkFull --> SuccessDlg["SaveSuccessDialog<br/>Окно успешного сохранения"]
        MetaCheck -- Нет --> SuccessDlg
    end

    Stage1 ~~~ Stage2 ~~~ Stage3

    SuccessDlg --> End([Завершение и очистка ОЗУ])
```
## 2. Ключевые правила работы с файловой системой

### 1. Валидация цепочки калибровок (`validate_session_file`)
* Модуль `axis_align` **не создает** новые файлы сессий с нуля: он работает поверх существующего файла сессии, созданного модулями базовой калибровки (`AccCalibration` или `MagCalibration`).
* Выбор целевой секции JSON определяется автоматически по входным аргументам `start_interactive_calibration`:
  * Если передан массив фильтрации `f` (4 массива) — проверяется секция `acc.calibration.state == "Completed"`, а результат сохраняется в `acc.axesAlignment`.
  * Если массив `f` не передан (`f=None`, 3 массива) — проверяется секция `mag.calibration.state == "Completed"`, а результат сохраняется в `mag.axesAlignment`.

### 2. Атомарная запись и обновление таймстемпа (`update_session_file`)
* Имя выбранного JSON-файла при сохранении выравнивания осей **не изменяется** (согласно стандарту `SessionFileFlow`).
* Любая модификация JSON-файла выполняется через временный буфер `.json.tmp` с принудительным сбросом кэша на диск (`os.fsync()`) и последующей атомарной заменой `tmp_path.replace(path)`.
* При записи обновляется поле `fileInfo.change_TimeStamp` в формате `YYYY_MM_DD_HH_MM`.

### 3. Проверка общего завершения сессии прибора (`count_completed_states`)
* После записи секции `axesAlignment` выполняется рекурсивный подсчёт всех подмодулей прибора со статусом `"state": "Completed"`.
* Если количество завершённых модулей достигает значения `fileInfo.required_Calibrations_Number`, корневой статус сессии `fileInfo.state` переводится в `"Completed"`.
* После успешного сохранения временная привязка `Last Calibration File Path` в `AppSettings.json` очищается, чтобы следующий запуск модуля не был привязан к уже обработанному файлу.
