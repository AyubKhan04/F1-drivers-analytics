"""The Power BI semantic model: tables, relationships and DAX measures, written as TMDL."""
import base64
import re
import uuid
import zlib
from pathlib import Path

NS = uuid.UUID("6f1d0f6e-6f31-4a50-9d0c-1f1950202600")
TAB = "\t"

INT, NUM, TXT, DATE = "int64", "double", "string", "dateTime"
M_TYPES = {INT: "Int64.Type", NUM: "type number", TXT: "type text", DATE: "type date"}

# table -> {column: (type, hidden)}
TABLES = {
    "Season": {"Year": (INT, 0), "Decade": (TXT, 0)},
    "Race": {"RaceID": (INT, 1), "Year": (INT, 1), "Round": (INT, 0), "Race Date": (DATE, 0),
             "Race": (TXT, 0), "Grand Prix": (TXT, 0), "Circuit": (TXT, 0), "Country": (TXT, 0),
             "Race Laps": (INT, 0), "Fuel Trend": (NUM, 0)},
    "Driver": {"DriverID": (INT, 1), "Driver": (TXT, 0), "Code": (TXT, 0), "Nationality": (TXT, 0),
               "First Season": (INT, 0), "Last Season": (INT, 0), "Years Active": (INT, 0),
               "Career Titles": (INT, 0)},
    "Constructor": {"ConstructorID": (INT, 1), "Constructor": (TXT, 0), "Constructor Country": (TXT, 0)},
    "Compound": {"Compound": (TXT, 0), "Compound Order": (INT, 1), "Tyre Type": (TXT, 0)},
    "Results": {"RaceID": (INT, 1), "DriverID": (INT, 1), "ConstructorID": (INT, 1), "Grid": (INT, 0),
                "Qualifying": (INT, 0), "Finish": (INT, 0), "Race Order": (INT, 0), "Result": (TXT, 0),
                "Laps": (INT, 0), "Race Points": (NUM, 0), "Pit Stop Count": (INT, 0),
                "Retired Reason": (TXT, 0), "IsStart": (INT, 1), "IsWin": (INT, 1), "IsPodium": (INT, 1),
                "IsPole": (INT, 1), "IsFastestLap": (INT, 1), "IsDNF": (INT, 1)},
    "Driver Season": {"Year": (INT, 1), "DriverID": (INT, 1), "Position": (INT, 0), "Points": (NUM, 0),
                      "IsChampion": (INT, 1)},
    "Constructor Season": {"Year": (INT, 1), "ConstructorID": (INT, 1), "Position": (INT, 0),
                           "Points": (NUM, 0), "IsChampion": (INT, 1)},
    "Round Standings": {"RaceID": (INT, 1), "DriverID": (INT, 1), "Position": (INT, 0), "Points": (NUM, 0)},
    "Stints": {"RaceID": (INT, 1), "DriverID": (INT, 1), "ConstructorID": (INT, 1), "Compound": (TXT, 1),
               "Stint": (INT, 0), "Start Lap": (INT, 0), "Stint Laps": (INT, 0), "Start Tyre Age": (INT, 0),
               "IsNewTyre": (INT, 1), "Clean Laps": (INT, 0), "Average Clean Lap": (NUM, 0),
               "Deg Slope": (NUM, 0), "Track Temp": (NUM, 0), "Air Temp": (NUM, 0), "Humidity": (NUM, 0),
               "IsRain": (INT, 1)},
    "Tyre Age": {"RaceID": (INT, 1), "Compound": (TXT, 1), "Lap of Stint": (INT, 0), "Lap Count": (INT, 0),
                 "Time Lost Total": (NUM, 0)},
    "Metric": {"Metric": (TXT, 0), "Metric Order": (INT, 1)},
}
SORT_BY = {("Compound", "Compound"): "Compound Order", ("Metric", "Metric"): "Metric Order"}
INLINE = {"Metric": "Metric,Metric Order\nWin rate,1\nPodium rate,2\nPole rate,3\nRetirement rate,4\n"}

# many side -> one side
RELATIONSHIPS = [
    ("Race", "Year", "Season"), ("Results", "RaceID", "Race"), ("Results", "DriverID", "Driver"),
    ("Results", "ConstructorID", "Constructor"), ("Driver Season", "Year", "Season"),
    ("Driver Season", "DriverID", "Driver"), ("Constructor Season", "Year", "Season"),
    ("Constructor Season", "ConstructorID", "Constructor"), ("Round Standings", "RaceID", "Race"),
    ("Round Standings", "DriverID", "Driver"), ("Stints", "RaceID", "Race"),
    ("Stints", "DriverID", "Driver"), ("Stints", "ConstructorID", "Constructor"),
    ("Stints", "Compound", "Compound"), ("Tyre Age", "RaceID", "Race"), ("Tyre Age", "Compound", "Compound"),
]

WHOLE, ONE, TWO, THREE, PCT, SIGNED = "#,0", "0.0", "0.00", "0.000", "0.0%", "+0;-0;0"



def in_season(dax):
    """Work a measure out for one season: the one picked, or the latest when several are in view."""
    inner = dax.replace("\n", "\n        ")
    return f"""VAR SeasonShown = MAX(Season[Year])
RETURN
    CALCULATE(
        {inner},
        Season[Year] = SeasonShown
    )"""


# table -> [(measure, format, DAX, description)]
MEASURES = {
    "Results": [
        ("Races", WHOLE, "DISTINCTCOUNT(Results[RaceID])", "Grands Prix with a result"),
        ("Starts", WHOLE, "SUM(Results[IsStart])", "Races the driver started"),
        ("Wins", WHOLE, "SUM(Results[IsWin])", "Grand Prix wins. Sprint wins are not counted"),
        ("Podiums", WHOLE, "SUM(Results[IsPodium])", "Top three finishes"),
        ("Poles", WHOLE, "SUM(Results[IsPole])", "Pole positions"),
        ("Fastest Laps", WHOLE, "SUM(Results[IsFastestLap])", "Fastest race laps"),
        ("Retirements", WHOLE, "SUM(Results[IsDNF])", "Races the driver did not finish"),
        ("Win Rate", PCT, "DIVIDE([Wins], [Starts])", "Wins per start"),
        ("Podium Rate", PCT, "DIVIDE([Podiums], [Starts])", "Podiums per start"),
        ("Pole Rate", PCT, "DIVIDE([Poles], [Starts])", "Poles per start"),
        ("Retirement Rate", PCT, "DIVIDE([Retirements], [Starts])", "Retirements per start"),
        ("Wins from Pole", WHOLE, "CALCULATE([Wins], Results[IsPole] = 1)", "Wins by the driver who took pole"),
        ("Pole Conversion", PCT, "DIVIDE([Wins from Pole], [Poles])", "Share of poles turned into wins"),
        ("Points per Start", TWO, "DIVIDE(SUM(Results[Race Points]), [Starts])",
         "Race points per start. Points systems changed over the years"),
        ("Drivers", WHOLE, "DISTINCTCOUNT(Results[DriverID])", "Drivers who entered a race"),
        ("Different Winners", WHOLE, "COUNTROWS(FILTER(VALUES(Results[DriverID]), [Wins] > 0))",
         "Drivers with at least one win"),
        ("Seasons Raced", WHOLE, "CALCULATE(DISTINCTCOUNT(Race[Year]), Results)", "Seasons with a race entry"),
        ("Grid Position", WHOLE, "MIN(Results[Grid])", "Starting place"),
        ("Places Gained", SIGNED, """SUMX(
    FILTER(Results, NOT ISBLANK(Results[Grid]) && NOT ISBLANK(Results[Finish])),
    Results[Grid] - Results[Finish]
)""", "Places gained from grid to finish, for classified finishers"),
        ("Average Grid (30+ Starts)", ONE, "IF([Starts] >= 30, AVERAGE(Results[Grid]))",
         "Average starting place for drivers with at least 30 starts in view"),
        ("Average Finish (30+ Starts)", ONE, "IF([Starts] >= 30, AVERAGE(Results[Finish]))",
         "Average classified finish for drivers with at least 30 starts in view"),
        ("Total Race Points", "0.##", "SUM(Results[Race Points])", "Points from Grands Prix, without sprints"),
        ("Race Winner", None, """CONCATENATEX(
    FILTER(VALUES(Driver[Driver]), [Wins] > 0),
    Driver[Driver], ", ", Driver[Driver]
)""", "Winning driver"),
        ("Pole Sitter", None, """CONCATENATEX(
    FILTER(VALUES(Driver[Driver]), [Poles] > 0),
    Driver[Driver], ", ", Driver[Driver]
)""", "Driver on pole"),
        ("Season Races", WHOLE, in_season("[Races]"), "Grands Prix in the season shown"),
        ("Season Winners", WHOLE, in_season("[Different Winners]"), "Drivers with a win in the season shown"),
        ("Season Race Winner", None, in_season("[Race Winner]"), "Winning driver, for races in the season shown"),
        ("Season Pole Sitter", None, in_season("[Pole Sitter]"), "Driver on pole, for races in the season shown"),
        ("Selected Race", None, 'SELECTEDVALUE(Race[Race], "Several races")', "Race shown on the detail page"),
        ("Selected Rate", PCT, """SWITCH(
    SELECTEDVALUE(Metric[Metric], "Win rate"),
    "Win rate", [Win Rate],
    "Podium rate", [Podium Rate],
    "Pole rate", [Pole Rate],
    "Retirement rate", [Retirement Rate]
)""", "The rate picked in the Metric slicer"),
        ("Qualified Rate", PCT, "IF([Starts] >= 30, [Selected Rate])",
         "Selected rate, for drivers with at least 30 starts in view"),
        ("Top 15 Rate", PCT, """VAR ThisRate = [Qualified Rate]
VAR DriverRank = RANKX(ALLSELECTED(Driver[Driver]), [Qualified Rate], , DESC)
RETURN
    IF(ThisRate > 0 && DriverRank <= 15, ThisRate)""", "Selected rate for the 15 highest drivers"),
        ("Top 10 Poles", WHOLE, """VAR PoleCount = [Poles]
VAR DriverRank = RANKX(ALLSELECTED(Driver[Driver]), [Poles], , DESC)
RETURN
    IF(PoleCount > 0 && DriverRank <= 10, PoleCount)""", "Poles for the ten highest drivers"),
    ],
    "Driver Season": [
        ("Titles", WHOLE, """VAR TitleCount = SUM('Driver Season'[IsChampion])
RETURN
    IF(TitleCount > 0, TitleCount)""", "World championships, blank for none"),
        ("Championship Points", "#,0.##", "SUM('Driver Season'[Points])", "Points counted for the title"),
        ("Season Shown", "0", "MAX(Season[Year])", "The season picked, or the latest one when several are in view"),
        ("Champion", None, in_season("""CONCATENATEX(
    FILTER(VALUES(Driver[Driver]), [Titles] > 0),
    Driver[Driver], ", ", Driver[Driver]
)"""), "World champion of the season shown"),
        ("Title Margin", "0.##", in_season("""CALCULATE([Championship Points], 'Driver Season'[Position] = 1)
    - CALCULATE([Championship Points], 'Driver Season'[Position] = 2)"""),
         "Points between first and second in the season shown"),
        ("Top 10 Points", "#,0.##", in_season("IF(MIN('Driver Season'[Position]) <= 10, [Championship Points])"),
         "Points for the top ten in the season shown"),
        ("Different Champions", WHOLE,
         "CALCULATE(DISTINCTCOUNT('Driver Season'[DriverID]), 'Driver Season'[IsChampion] = 1)",
         "Drivers with at least one title"),
    ],
    "Constructor Season": [
        ("Constructor Points", "#,0.##", in_season("SUM('Constructor Season'[Points])"),
         "Constructors' championship points in the season shown"),
    ],
    "Round Standings": [
        ("Title Race Points", "#,0.##", in_season("""IF(
    NOT ISBLANK(MIN('Driver Season'[Position])) && MIN('Driver Season'[Position]) <= 5,
    SUM('Round Standings'[Points])
)"""), "Points after each round for the top five in the season shown"),
    ],
    "Stints": [
        ("Stint Count", WHOLE, "COUNTROWS(Stints)", "Tyre stints"),
        ("Tyre Laps", WHOLE, "SUM(Stints[Stint Laps])", "Laps run on the tyres in view"),
        ("Average Stint Length", ONE, "AVERAGE(Stints[Stint Laps])", "Average laps per stint"),
        ("Tyre Degradation", THREE, """VAR Measured = FILTER(Stints, NOT ISBLANK(Stints[Deg Slope]))
RETURN
    DIVIDE(
        SUMX(Measured, Stints[Deg Slope] * Stints[Clean Laps]),
        SUMX(Measured, Stints[Clean Laps])
    )""", "Seconds lost per lap as tyres age, after removing the fuel and track trend"),
        ("Average Track Temp", ONE, "AVERAGE(Stints[Track Temp])", "Average track temperature in C"),
        ("Average Air Temp", ONE, "AVERAGE(Stints[Air Temp])", "Average air temperature in C"),
        ("Tyre Strategy", None, """IF(
    [Starts] > 0 && HASONEVALUE(Driver[Driver]) && HASONEVALUE(Race[RaceID]),
    CONCATENATEX(Stints, Stints[Compound] & " " & Stints[Stint Laps], ", ", Stints[Stint], ASC)
)""", "Compound and laps for each stint, in order"),
    ],
    "Tyre Age": [
        ("Time Lost to Tyre Age", THREE, """VAR LapsHere = SUM('Tyre Age'[Lap Count])
VAR BusiestLap =
    MAXX(
        ALLSELECTED('Tyre Age'[Lap of Stint]),
        CALCULATE(SUM('Tyre Age'[Lap Count]))
    )
RETURN
    IF(
        LapsHere >= 5 && LapsHere >= 0.1 * BusiestLap,
        DIVIDE(SUM('Tyre Age'[Time Lost Total]), LapsHere)
    )""", "Seconds slower than the start of the stint, where enough laps exist"),
    ],
}


def tag(*parts):
    return str(uuid.uuid5(NS, "/".join(parts)))


def quote(name):
    return name if name.isidentifier() else f"'{name}'"


def pack(csv_text):
    packer = zlib.compressobj(9, zlib.DEFLATED, -15)
    return base64.b64encode(packer.compress(csv_text.encode()) + packer.flush()).decode()


def m_source(csv_text, columns):
    """Power Query that carries the table inside the file, so opening it needs no paths or logins."""
    types = ", ".join(f'{{"{c}", {M_TYPES[t]}}}' for c, (t, _) in columns.items())
    return [
        "let",
        f'    Packed = "{pack(csv_text)}",',
        "    Unpacked = Binary.Decompress(Binary.FromText(Packed, BinaryEncoding.Base64), Compression.Deflate),",
        f'    Csv = Csv.Document(Unpacked, [Delimiter = ",", Columns = {len(columns)}, Encoding = 65001, '
        "QuoteStyle = QuoteStyle.Csv]),",
        "    Promoted = Table.PromoteHeaders(Csv, [PromoteAllScalars = true]),",
        '    Blanks = Table.ReplaceValue(Promoted, "", null, Replacer.ReplaceValue, Table.ColumnNames(Promoted)),',
        f'    Typed = Table.TransformColumnTypes(Blanks, {{{types}}}, "en-US")',
        "in",
        "    Typed",
    ]


def table_tmdl(name, columns, csv_text):
    out = [f"table {quote(name)}", f"\tlineageTag: {tag(name)}", ""]
    for measure, fmt, dax, note in MEASURES.get(name, []):
        lines = dax.split("\n")
        out.append(f"\t/// {note}")
        if len(lines) == 1:
            out.append(f"\tmeasure {quote(measure)} = {dax}")
        else:
            out.append(f"\tmeasure {quote(measure)} =")
            out += [TAB * 3 + line for line in lines]
        if fmt:
            out.append(f"\t\tformatString: {fmt}")
        out += [f"\t\tlineageTag: {tag(name, 'measure', measure)}", ""]
    for column, (kind, hidden) in columns.items():
        out += [f"\tcolumn {quote(column)}", f"\t\tdataType: {kind}"]
        if hidden:
            out.append("\t\tisHidden")
        if kind == DATE:
            out.append("\t\tformatString: yyyy-mm-dd")
        elif kind == INT:
            out.append("\t\tformatString: 0")
        out += [f"\t\tlineageTag: {tag(name, column)}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {column}"]
        if (name, column) in SORT_BY:
            out.append(f"\t\tsortByColumn: {quote(SORT_BY[name, column])}")
        out += ["", "\t\tannotation SummarizationSetBy = User", ""]
    out += [f"\tpartition {quote(name)} = m", "\t\tmode: import", "\t\tsource ="]
    out += [TAB * 4 + line for line in m_source(csv_text, columns)]
    return "\n".join(out) + "\n"


def update_data(folder: Path, data: Path):
    """Replace only the data packed inside an existing model, so edits made in Power BI Desktop stay."""
    for name in TABLES.keys() - INLINE.keys():
        path = folder / "definition" / "tables" / f"{name}.tmdl"
        packed = pack((data / f"{name}.csv").read_text(encoding="utf-8"))
        text, found = re.subn(r'(?<=Packed = ")[^"]*', packed, path.read_text(encoding="utf-8"))
        if found != 1:
            raise SystemExit(f"{path}: expected one packed table, found {found}")
        path.write_text(text, encoding="utf-8")


def write_model(folder: Path, data: Path):
    definition = folder / "definition"
    (definition / "tables").mkdir(parents=True, exist_ok=True)
    for name, columns in TABLES.items():
        text = INLINE.get(name) or (data / f"{name}.csv").read_text(encoding="utf-8")
        header = [h.strip('"') for h in text.split("\n", 1)[0].strip().split(",")]
        assert header == list(columns), (name, header)
        (definition / "tables" / f"{name}.tmdl").write_text(table_tmdl(name, columns, text), encoding="utf-8")

    (definition / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1601\n")
    refs = "\n".join(f"ref table {quote(t)}" for t in TABLES)
    (definition / "model.tmdl").write_text(
        "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
        "\tdiscourageImplicitMeasures\n\tsourceQueryCulture: en-US\n\tdataAccessOptions\n"
        "\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n\n"
        f"annotation __PBI_TimeIntelligenceEnabled = 0\n\n{refs}\n")
    lines = []
    for many, column, one in RELATIONSHIPS:
        lines += [f"relationship {tag('rel', many, column)}", f"\tfromColumn: {quote(many)}.{quote(column)}",
                  f"\ttoColumn: {quote(one)}.{quote(column)}", ""]
    (definition / "relationships.tmdl").write_text("\n".join(lines))
