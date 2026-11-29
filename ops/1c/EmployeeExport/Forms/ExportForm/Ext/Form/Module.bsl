&НаСервере
Процедура OnCreateAtServer(Cancel, StandardProcessing)
    ApiHost = "127.0.0.1";
    ApiPort = 8000;
    UseTLS = Ложь;
КонецПроцедуры

&НаКлиенте
Процедура RunExport(Command)
    Result = ExportAtServer();
    Сообщить(СтрШаблон("Выгрузка завершена. Добавлено: %1. Обновлено: %2. Без изменений: %3.",
        Result.created, Result.updated, Result.unchanged));
КонецПроцедуры

&НаСервере
Функция ExportAtServer()
    ProcessorObject = РеквизитФормыВЗначение("Объект");
    Возврат ProcessorObject.ExportEmployees(ApiHost, ApiPort, AdminEmail, AdminPassword, UseTLS);
КонецФункции

&НаКлиенте
Процедура PullEmployees(Command)
    Сообщить(PullAtServer());
КонецПроцедуры

&НаСервере
Функция PullAtServer()
    ProcessorObject = РеквизитФормыВЗначение("Объект");
    Result = ProcessorObject.LoadProjectEmployees(ApiHost, ApiPort, AdminEmail, AdminPassword, UseTLS);
    DisplayImportResults(Result);
    Возврат СтрШаблон("Добавлено: %1. Обновлено: %2. Без изменений: %3. Пропущено: %4.",
        Result.created, Result.updated, Result.unchanged, Result.skipped);
КонецФункции

&НаКлиенте
Асинх Процедура SaveExchangeFile(Command)
    FileAddress = MakeFileAtServer();
    DialogOptions = Новый ПараметрыДиалогаПолученияФайлов;
    Ждать ПолучитьФайлССервераАсинх(FileAddress, "employees-1c.json", DialogOptions);
КонецПроцедуры

&НаСервере
Функция MakeFileAtServer()
    ProcessorObject = РеквизитФормыВЗначение("Объект");
    FileData = ПолучитьДвоичныеДанныеИзСтроки(ProcessorObject.ExportEmployeesJSON());
    Возврат ПоместитьВоВременноеХранилище(FileData, УникальныйИдентификатор);
КонецФункции

&НаКлиенте
Асинх Процедура LoadExchangeFile(Command)
    DialogOptions = Новый ПараметрыДиалогаПомещенияФайлов;
    DialogOptions.Заголовок = "Выберите файл сотрудников из проекта";
    DialogOptions.Фильтр = "Файлы JSON (*.json)|*.json";
    Uploaded = Ждать ПоместитьФайлНаСерверАсинх(, , , DialogOptions, УникальныйИдентификатор);
    Если Uploaded = Неопределено Или Uploaded.ПомещениеФайлаОтменено Тогда
        Возврат;
    КонецЕсли;
    Сообщить(ImportAtServer(Uploaded.Адрес));
КонецПроцедуры

&НаСервере
Функция ImportAtServer(FileAddress)
    FileData = ПолучитьИзВременногоХранилища(FileAddress);
    УдалитьИзВременногоХранилища(FileAddress);
    ProcessorObject = РеквизитФормыВЗначение("Объект");
    Result = ProcessorObject.ImportEmployeesFile(FileData);
    DisplayImportResults(Result);
    Возврат СтрШаблон("Обновлено: %1. Без изменений: %2. Пропущено: %3.",
        Result.updated, Result.unchanged, Result.skipped);
КонецФункции

&НаСервере
Процедура DisplayImportResults(Result)
    ImportResults.Очистить();
    Для Каждого Row Из Result.employees Цикл
        DisplayRow = ImportResults.Добавить();
        DisplayRow.EmployeeName = Row.name;
        DisplayRow.TelegramURL = Row.telegram_url;
        DisplayRow.TelegramID = Row.telegram_id;
    КонецЦикла;
КонецПроцедуры
