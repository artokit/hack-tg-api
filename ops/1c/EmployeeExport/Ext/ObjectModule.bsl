Функция ExportEmployees(ApiHost, ApiPort, Email, Password, UseTLS) Экспорт
    Connection = ConnectToApi(ApiHost, ApiPort, UseTLS);
    Headers = LoginHeaders(Connection, Email, Password);
    CollectionPath = "/integrations/1c/employees";

    Employees = EmployeeSelection();
    Result = Новый Структура("created,updated,unchanged", 0, 0, 0);
    Пока Employees.Следующий() Цикл
        ExportEmployee(Connection, Headers, CollectionPath, EmployeePayload(Employees), Result);
    КонецЦикла;
    Возврат Result;
КонецФункции

Функция LoadProjectEmployees(ApiHost, ApiPort, Email, Password, UseTLS) Экспорт
    Connection = ConnectToApi(ApiHost, ApiPort, UseTLS);
    Headers = LoginHeaders(Connection, Email, Password);
    Rows = Новый Массив;
    Seen = Новый Соответствие;
    Page = 1;
    PageSize = 100;
    Пока Истина Цикл
        Path = "/employees?page_size=100&page=" + Формат(Page, "ЧГ=0");
        Response = Connection.Получить(Новый HTTPЗапрос(Path, Headers));
        RequireStatus(Response, 200, "Загрузка", "списка сотрудников");
        Data = ReadResponseJSON(Response);
        Для Каждого Item Из Data.items Цикл
            ExternalId = ?(Item.one_c_id = Неопределено Или ТипЗнч(Item.one_c_id) = Тип("Null"),
                Item.id, Item.one_c_id);
            Row = ReadEmployee(Новый Структура("external_id,name,telegram_url,telegram_id",
                ExternalId, Item.display_name, Item.telegram_url, Item.telegram_id), Rows.Количество() + 1);
            Если Seen.Получить(Row.external_id) = Неопределено Тогда
                Seen.Вставить(Row.external_id, Истина);
                Rows.Добавить(Row);
            КонецЕсли;
        КонецЦикла;
        Если Data.items.Количество() = 0 Или Page * PageSize >= Data.total Тогда
            Прервать;
        КонецЕсли;
        Page = Page + 1;
    КонецЦикла;
    Возврат ApplyEmployees(Rows, Истина);
КонецФункции

Функция ConnectToApi(ApiHost, ApiPort, UseTLS)
    Host = СокрЛП(ApiHost);
    Если ПустаяСтрока(Host) Или ApiPort < 1 Или ApiPort > 65535 Тогда
        ВызватьИсключение "Заполните адрес сервера и порт.";
    КонецЕсли;
    SecureConnection = Неопределено;
    Если UseTLS Тогда
        SecureConnection = Новый ЗащищенноеСоединениеOpenSSL(, Новый СертификатыУдостоверяющихЦентровОС);
    ИначеЕсли НРег(Host) <> "localhost" И Host <> "127.0.0.1" Тогда
        ВызватьИсключение "Для удалённого API включите HTTPS.";
    КонецЕсли;
    Возврат Новый HTTPСоединение(Host, ApiPort, , , , 30, SecureConnection);
КонецФункции

Функция LoginHeaders(Connection, Email, Password)
    Если ПустаяСтрока(Email) Или ПустаяСтрока(Password) Тогда
        ВызватьИсключение "Введите почту и пароль администратора проекта.";
    КонецЕсли;
    Headers = Новый Соответствие;
    Headers.Вставить("Content-Type", "application/json; charset=utf-8");
    Response = SendJSON(Connection, Headers, "POST", "/auth/login",
        Новый Структура("email,password", СокрЛП(Email), Password));
    Если Response.КодСостояния = 401 Тогда
        ВызватьИсключение "Неверная почта или пароль администратора.";
    КонецЕсли;
    RequireStatus(Response, 200, "Вход", "администратора");
    Data = ReadResponseJSON(Response);
    Headers.Вставить("Authorization", "Bearer " + Data.access_token);
    Возврат Headers;
КонецФункции

Функция ReadResponseJSON(Response)
    Reader = Новый ЧтениеJSON;
    Reader.УстановитьСтроку(Response.ПолучитьТелоКакСтроку(КодировкаТекста.UTF8));
    Data = ПрочитатьJSON(Reader);
    Reader.Закрыть();
    Возврат Data;
КонецФункции

Функция EmployeeSelection()
    EmployeeQuery = Новый Запрос;
    LinkExpression = ?(EmployeeStringAttribute("TelegramURL") = Неопределено, "NULL", "Сотрудники.TelegramURL");
    EmployeeQuery.Текст = СтрШаблон(
        "ВЫБРАТЬ РАЗРЕШЕННЫЕ
        |    Сотрудники.Ссылка КАК EmployeeRef,
        |    Сотрудники.Наименование КАК EmployeeName,
        |    %1 КАК TelegramURL
        |ИЗ Справочник.Сотрудники КАК Сотрудники
        |ГДЕ НЕ Сотрудники.ПометкаУдаления
        |УПОРЯДОЧИТЬ ПО Сотрудники.Ссылка", LinkExpression);
    Возврат EmployeeQuery.Выполнить().Выбрать();
КонецФункции

Функция EmployeeStringAttribute(Name)
    Attribute = Метаданные.Справочники.Сотрудники.Реквизиты.Найти(Name);
    Если Attribute <> Неопределено И Attribute.Тип.СодержитТип(Тип("Строка")) Тогда
        Возврат Attribute;
    КонецЕсли;
    Возврат Неопределено;
КонецФункции

Функция EmployeePayload(Employee)
    EmployeeName = СокрЛП(Employee.EmployeeName);
    Если ПустаяСтрока(EmployeeName) Или СтрДлина(EmployeeName) > 255 Тогда
        ВызватьИсключение "У сотрудника должно быть заполнено имя длиной до 255 символов.";
    КонецЕсли;
    Payload = Новый Структура("external_id,name",
        Строка(Employee.EmployeeRef.УникальныйИдентификатор()), EmployeeName);
    Если ТипЗнч(Employee.TelegramURL) = Тип("Строка") Тогда
        Link = СокрЛП(Employee.TelegramURL);
        Если Не ПустаяСтрока(Link) Тогда
            Link = NormalizeTelegramURL(Link);
            Если Link = Неопределено Тогда
                ВызватьИсключение СтрШаблон("Проверьте Telegram сотрудника «%1». Введите username или ссылку t.me. В имени допустимы латиница, цифры и подчёркивание, до 32 символов.", EmployeeName);
            КонецЕсли;
            Payload.Вставить("telegram_url", Link);
        КонецЕсли;
    КонецЕсли;
    Возврат Payload;
КонецФункции

Функция ExportEmployeesJSON() Экспорт
    Employees = EmployeeSelection();
    Rows = Новый Массив;
    Пока Employees.Следующий() Цикл
        Если Rows.Количество() >= 5000 Тогда
            ВызватьИсключение "Один файл может содержать до 5000 сотрудников.";
        КонецЕсли;
        Rows.Добавить(EmployeePayload(Employees));
    КонецЦикла;
    JSONText = SerializeJSON(Новый Структура("version,employees", 1, Rows));
    CheckFileSize(ПолучитьДвоичныеДанныеИзСтроки(JSONText).Размер());
    Возврат JSONText;
КонецФункции

Функция ImportEmployeesFile(FileData) Экспорт
    CheckFileSize(FileData.Размер());
    JSONText = ПолучитьСтрокуИзДвоичныхДанных(FileData, КодировкаТекста.UTF8);
    Если Лев(JSONText, 1) = Символ(65279) Тогда
        JSONText = Сред(JSONText, 2);
    КонецЕсли;
    OriginalBytes = Base64Строка(FileData);
    Если OriginalBytes <> Base64Строка(ПолучитьДвоичныеДанныеИзСтроки(JSONText))
        И OriginalBytes <> Base64Строка(ПолучитьДвоичныеДанныеИзСтроки(JSONText, КодировкаТекста.UTF8, Истина)) Тогда
        ВызватьИсключение "Файл должен быть в кодировке UTF-8.";
    КонецЕсли;
    Возврат ImportEmployeesJSON(JSONText);
КонецФункции

Функция ImportEmployeesJSON(JSONText) Экспорт
    CheckFileSize(ПолучитьДвоичныеДанныеИзСтроки(JSONText).Размер());
    Reader = Новый ЧтениеJSON;
    Reader.УстановитьСтроку(JSONText);
    Package = ПрочитатьJSON(Reader);
    Если Reader.Прочитать() Тогда
        ВызватьИсключение "После объекта обмена в файле имеются лишние данные.";
    КонецЕсли;
    Reader.Закрыть();
    Если ТипЗнч(Package) <> Тип("Структура") Или Не Package.Свойство("version")
        Или ТипЗнч(Package.version) <> Тип("Число") Или Package.version <> 1
        Или Не Package.Свойство("employees") Или ТипЗнч(Package.employees) <> Тип("Массив") Тогда
        ВызватьИсключение "Ожидается файл обмена версии 1 с массивом employees.";
    КонецЕсли;
    Если Package.employees.Количество() > 5000 Тогда
        ВызватьИсключение "Один файл может содержать до 5000 сотрудников.";
    КонецЕсли;
    Rows = Новый Массив;
    Seen = Новый Соответствие;
    Для Каждого Item Из Package.employees Цикл
        Row = ReadEmployee(Item, Rows.Количество() + 1);
        Если Seen.Получить(Row.external_id) <> Неопределено Тогда
            ВызватьИсключение СтрШаблон("Сотрудник %1 встречается в файле несколько раз.", Row.external_id);
        КонецЕсли;
        Seen.Вставить(Row.external_id, Истина);
        Rows.Добавить(Row);
    КонецЦикла;

    Возврат ApplyEmployees(Rows);
КонецФункции

Функция ApplyEmployees(Rows, CreateMissing = Ложь)
    Result = Новый Структура("created,updated,unchanged,skipped,employees", 0, 0, 0, 0, Rows);
    CatalogMetadata = Метаданные.Справочники.Сотрудники;
    LinkAttribute = EmployeeStringAttribute("TelegramURL");
    HasIDAttribute = EmployeeStringAttribute("TelegramID") <> Неопределено;
    НачатьТранзакцию();
    Попытка
        Для Каждого Row Из Rows Цикл
            ApplyEmployee(Row, Result, CatalogMetadata.ДлинаНаименования, LinkAttribute, HasIDAttribute, CreateMissing);
        КонецЦикла;
        ЗафиксироватьТранзакцию();
    Исключение
        ОтменитьТранзакцию();
        ВызватьИсключение;
    КонецПопытки;
    Возврат Result;
КонецФункции

Функция ReadEmployee(Item, RowNumber)
    Если ТипЗнч(Item) <> Тип("Структура") Или Не Item.Свойство("external_id")
        Или ТипЗнч(Item.external_id) <> Тип("Строка") Или Не Item.Свойство("name")
        Или ТипЗнч(Item.name) <> Тип("Строка") Тогда
        ВызватьИсключение СтрШаблон("Строка %1: требуются текстовые поля external_id и name.", RowNumber);
    КонецЕсли;
    Попытка
        EmployeeId = Новый УникальныйИдентификатор(Item.external_id);
    Исключение
        ВызватьИсключение СтрШаблон("Строка %1: указан некорректный UUID.", RowNumber);
    КонецПопытки;
    Если Строка(EmployeeId) <> НРег(Item.external_id) Тогда
        ВызватьИсключение СтрШаблон("Строка %1: указан некорректный UUID.", RowNumber);
    КонецЕсли;
    EmployeeName = СокрЛП(Item.name);
    Если ПустаяСтрока(EmployeeName) Или СтрДлина(EmployeeName) > 255 Тогда
        ВызватьИсключение СтрШаблон("Строка %1: имя должно содержать от 1 до 255 символов.", RowNumber);
    КонецЕсли;
    Link = "";
    HasLink = Item.Свойство("telegram_url");
    Если HasLink И Item.telegram_url <> Неопределено И ТипЗнч(Item.telegram_url) <> Тип("Null") Тогда
        Link = NormalizeTelegramURL(Item.telegram_url);
        Если Link = Неопределено Тогда
            ВызватьИсключение СтрШаблон("Строка %1: укажите имя Telegram латиницей или ссылку t.me.", RowNumber);
        КонецЕсли;
    КонецЕсли;
    TelegramID = "";
    HasTelegramID = Item.Свойство("telegram_id");
    Если HasTelegramID И ТипЗнч(Item.telegram_id) = Тип("Число") Тогда
        TelegramID = Формат(Item.telegram_id, "ЧГ=0");
    КонецЕсли;
    Возврат Новый Структура("external_id,name,telegram_url,has_link,telegram_id,has_telegram_id",
        EmployeeId, EmployeeName, Link, HasLink, TelegramID, HasTelegramID);
КонецФункции

Функция NormalizeTelegramURL(Contact)
    Если ТипЗнч(Contact) <> Тип("Строка") Тогда
        Возврат Неопределено;
    КонецЕсли;
    Handle = СокрЛП(Contact);
    LowerContact = НРег(Handle);
    Для Каждого Prefix Из СтрРазделить("https://t.me/|http://t.me/|t.me/|@", "|") Цикл
        Если СтрНачинаетсяС(LowerContact, Prefix) Тогда
            Handle = Сред(Handle, СтрДлина(Prefix) + 1);
            Если Prefix <> "@" И Прав(Handle, 1) = "/" Тогда
                Handle = Лев(Handle, СтрДлина(Handle) - 1);
            КонецЕсли;
            Прервать;
        КонецЕсли;
    КонецЦикла;
    Если ПустаяСтрока(Handle) Или СтрДлина(Handle) > 32 Тогда
        Возврат Неопределено;
    КонецЕсли;
    Allowed = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_";
    Для CharIndex = 1 По СтрДлина(Handle) Цикл
        Если СтрНайти(Allowed, Сред(Handle, CharIndex, 1)) = 0 Тогда
            Возврат Неопределено;
        КонецЕсли;
    КонецЦикла;
    Возврат "https://t.me/" + Handle;
КонецФункции

Процедура ApplyEmployee(Row, Result, MaxNameLength, LinkAttribute, HasIDAttribute, CreateMissing)
    EmployeeRef = Справочники.Сотрудники.ПолучитьСсылку(Row.external_id);
    Employee = EmployeeRef.ПолучитьОбъект();
    IsNew = Employee = Неопределено;
    Если (IsNew И Не CreateMissing) Или (Не IsNew И Employee.ПометкаУдаления) Тогда
        Result.skipped = Result.skipped + 1;
        Возврат;
    КонецЕсли;
    Если MaxNameLength > 0 И СтрДлина(Row.name) > MaxNameLength Тогда
        ВызватьИсключение СтрШаблон("Имя сотрудника %1 превышает длину поля справочника (%2).",
            Row.external_id, MaxNameLength);
    КонецЕсли;
    Если IsNew Тогда
        Employee = Справочники.Сотрудники.СоздатьЭлемент();
        Employee.УстановитьСсылкуНового(EmployeeRef);
    КонецЕсли;
    Changed = IsNew Или Employee.Наименование <> Row.name;
    Если Changed Тогда
        Employee.Наименование = Row.name;
    КонецЕсли;
    Если LinkAttribute <> Неопределено Тогда
        Если Row.has_link Тогда
            MaxLength = LinkAttribute.Тип.КвалификаторыСтроки.Длина;
            Если MaxLength > 0 И СтрДлина(Row.telegram_url) > MaxLength Тогда
                ВызватьИсключение СтрШаблон("Ссылка сотрудника %1 превышает длину поля TelegramURL.", Row.external_id);
            КонецЕсли;
            Если Employee.TelegramURL <> Row.telegram_url Тогда
                Employee.TelegramURL = Row.telegram_url;
                Changed = Истина;
            КонецЕсли;
        Иначе
            Row.telegram_url = Employee.TelegramURL;
        КонецЕсли;
    КонецЕсли;
    Если HasIDAttribute Тогда
        Если Не Row.has_telegram_id Тогда
            Row.telegram_id = Employee.TelegramID;
        ИначеЕсли Employee.TelegramID <> Row.telegram_id Тогда
            Employee.TelegramID = Row.telegram_id;
            Changed = Истина;
        КонецЕсли;
    КонецЕсли;
    Если Changed Тогда
        Employee.Записать();
        Если IsNew Тогда
            Result.created = Result.created + 1;
        Иначе
            Result.updated = Result.updated + 1;
        КонецЕсли;
    Иначе
        Result.unchanged = Result.unchanged + 1;
    КонецЕсли;
КонецПроцедуры

Процедура CheckFileSize(ByteCount)
    Если ByteCount > 5242880 Тогда
        ВызватьИсключение "Размер файла превышает 5 МиБ.";
    КонецЕсли;
КонецПроцедуры

Процедура ExportEmployee(Connection, Headers, CollectionPath, Payload, Result)
    ExternalId = Payload.external_id;
    EmployeePath = CollectionPath + "/" + ExternalId;
    LookupRequest = Новый HTTPЗапрос(EmployeePath, Headers);
    Response = Connection.Получить(LookupRequest);
    Если Response.КодСостояния = 404 Тогда
        Response = SendJSON(Connection, Headers, "POST", CollectionPath, Payload);
        Если Response.КодСостояния = 201 Тогда
            SavedEmployee = ReadResponseJSON(Response);
            Если НРег(SavedEmployee.employee_id) = НРег(ExternalId) Тогда
                Result.updated = Result.updated + 1;
            Иначе
                Result.created = Result.created + 1;
            КонецЕсли;
            Возврат;
        КонецЕсли;
        RequireStatus(Response, 409, "Создание", ExternalId);
        Response = Connection.Получить(LookupRequest);
    КонецЕсли;
    RequireStatus(Response, 200, "Чтение", ExternalId);
    StoredEmployee = ReadResponseJSON(Response);
    Если StoredEmployee.name <> Payload.name
        Или (Payload.Свойство("telegram_url") И StoredEmployee.telegram_url <> Payload.telegram_url) Тогда
        Payload.Удалить("external_id");
        Response = SendJSON(Connection, Headers, "PATCH", EmployeePath, Payload);
        RequireStatus(Response, 200, "Обновление", ExternalId);
        Result.updated = Result.updated + 1;
    Иначе
        Result.unchanged = Result.unchanged + 1;
    КонецЕсли;
КонецПроцедуры

Функция SendJSON(Connection, Headers, Method, Path, Payload)
    Request = Новый HTTPЗапрос(Path, Headers);
    Request.УстановитьТелоИзСтроки(SerializeJSON(Payload), КодировкаТекста.UTF8, ИспользованиеByteOrderMark.НеИспользовать);
    Возврат Connection.ВызватьHTTPМетод(Method, Request);
КонецФункции

Функция SerializeJSON(Payload)
    Writer = Новый ЗаписьJSON;
    Writer.УстановитьСтроку();
    ЗаписатьJSON(Writer, Payload);
    Возврат Writer.Закрыть();
КонецФункции

Процедура RequireStatus(Response, ExpectedStatus, Operation, ExternalId)
    Если Response.КодСостояния <> ExpectedStatus Тогда
        ВызватьИсключение СтрШаблон("%1 сотрудника %2. API вернул HTTP %3.", Operation, ExternalId, Response.КодСостояния);
    КонецЕсли;
КонецПроцедуры
