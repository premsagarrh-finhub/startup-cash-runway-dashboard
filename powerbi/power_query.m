// =====================================================================
// Power Query (M) for the Startup Cash & Runway dashboard.
// 1. Manage parameters > New: DataFolder (Text) = full path to this repo's data\ folder, with trailing backslash.
// 2. One Blank query per block below (Advanced editor), named exactly as in the header.
// =====================================================================

// ---------- query: dim_date ----------
let
    Source  = Csv.Document(File.Contents(DataFolder & "dim_date.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed   = Table.TransformColumnTypes(Headers, {{"date", type date}, {"year", Int64.Type}, {"month_no", Int64.Type},
                {"month", type text}, {"quarter", type text}, {"is_actual", Int64.Type}}),
    Label   = Table.AddColumn(Typed, "month_label", each Date.ToText([date], "MMM yy"), type text),
    Status  = Table.AddColumn(Label, "period_type", each if [is_actual] = 1 then "Actual" else "Forecast", type text)
in
    Status

// ---------- query: dim_scenario ----------
let
    Source  = Csv.Document(File.Contents(DataFolder & "dim_scenario.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed   = Table.TransformColumnTypes(Headers, {{"scenario", type text}, {"description", type text}, {"sort_order", Int64.Type}})
in
    Typed

// ---------- query: fact_monthly ----------
let
    Source  = Csv.Document(File.Contents(DataFolder & "fact_monthly.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    TextCols = {"date", "scenario"},
    NumCols = List.Difference(Table.ColumnNames(Headers), TextCols),
    Blanks  = Table.ReplaceValue(Headers, "", null, Replacer.ReplaceValue, NumCols),     // early months have no YoY / 12m metrics
    Typed   = Table.TransformColumnTypes(Blanks, {{"date", type date}, {"scenario", type text}}
                & List.Transform(NumCols, each {_, type number}), "en-GB"),
    // Guard rail: every scenario must carry the same actuals, otherwise stop the refresh
    Actuals = Table.SelectRows(Typed, each [is_actual] = 1),
    Check   = Table.Group(Actuals, {"date"}, {{"spread", each List.Max([closing_cash]) - List.Min([closing_cash]), type number}}),
    Ok      = List.Max(Check[spread]) < 1,
    Result  = if Ok then Typed else error "Actual months differ between scenarios - check the model export"
in
    Result

// ---------- query: fact_cash_daily ----------
let
    Source  = Csv.Document(File.Contents(DataFolder & "fact_cash_daily.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed   = Table.TransformColumnTypes(Headers, {{"date", type date}, {"week_ending", type date}, {"line", type text},
                {"category", type text}, {"amount", Currency.Type}, {"counterparty", type text}}, "en-GB"),
    Flow    = Table.AddColumn(Typed, "direction", each if [amount] >= 0 then "Receipts" else "Payments", type text)
in
    Flow

// ---------- query: fact_ar_open ----------
let
    Source  = Csv.Document(File.Contents(DataFolder & "fact_ar_open.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Blanks  = Table.ReplaceValue(Headers, "", null, Replacer.ReplaceValue, {"expected_payment_date"}),   // doubtful invoices have no date
    Typed   = Table.TransformColumnTypes(Blanks, {{"invoice_id", type text}, {"customer", type text}, {"invoice_date", type date},
                {"due_date", type date}, {"amount", Currency.Type}, {"billing", type text}, {"days_overdue", Int64.Type},
                {"ageing_bucket", type text}, {"expected_payment_date", type date}, {"status", type text}}, "en-GB"),
    Order   = Table.AddColumn(Typed, "bucket_order", each List.PositionOf({"Current", "1-30", "31-60", "61-90", "90+"}, [ageing_bucket]), Int64.Type)
in
    Order

// ---------- query: fact_ap_open ----------
let
    Source  = Csv.Document(File.Contents(DataFolder & "fact_ap_open.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed   = Table.TransformColumnTypes(Headers, {{"bill_id", type text}, {"supplier", type text}, {"bill_date", type date},
                {"due_date", type date}, {"amount", Currency.Type}}, "en-GB")
in
    Typed

// ---------- query: _Measures ----------
let
    Source = #table({"x"}, {})
in
    Source
