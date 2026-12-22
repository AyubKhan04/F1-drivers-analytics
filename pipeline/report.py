"""The Power BI report: five pages of visuals, written in the PBIR format."""
import json
import shutil
from pathlib import Path

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
COMPOUND_COLOURS = {"Soft": "#D5281E", "Medium": "#E0A800", "Hard": "#70757D",
                    "Intermediate": "#008A17", "Wet": "#257DE0"}
ACCENT, INK, MUTED, LINE, PAGE = "#D5281E", "#191919", "#5F6368", "#E3E5E8", "#F4F5F7"


def col(table, name, label=None):
    return ("Column", table, name, label)


def mea(table, name, label=None):
    return ("Measure", table, name, label)


def lit(value):
    if isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, (int, float)):
        text = f"{value}D"
    else:
        text = "'" + value.replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": text}}}


def colour(value):
    return {"solid": {"color": lit(value)}}


def field_expr(field, source=None):
    kind, table, name, _ = field
    ref = {"Source": source} if source else {"Entity": table}
    return {kind: {"Expression": {"SourceRef": ref}, "Property": name}}


def projection(field, active=None):
    kind, table, name, label = field
    out = {"field": field_expr(field), "queryRef": f"{table}.{name}", "nativeQueryRef": name}
    if active is not None:
        out["active"] = active
    if label:
        out["displayName"] = label
    return out


def in_filter(field, value):
    literal = f"{value}L" if isinstance(value, int) else "'" + value.replace("'", "''") + "'"
    return {"Version": 2, "From": [{"Name": "t", "Entity": field[1], "Type": 0}],
            "Where": [{"Condition": {"In": {"Expressions": [field_expr(field, "t")],
                                            "Values": [[{"Literal": {"Value": literal}}]]}}}]}


def props(**values):
    return [{"properties": values}]


def visual(name, kind, box, roles=None, title=None, sort=None, objects=None, only=None, alt=None):
    """box is (x, y, width, height); roles maps a field well to its fields; only is (field, value)."""
    x, y, w, h = box
    body = {"visualType": kind}
    if roles:
        state = {}
        for role, fields in roles.items():
            axis = role in ("Category", "Rows")
            state[role] = {"projections": [projection(f, (i == 0) if axis else None)
                                           for i, f in enumerate(fields)]}
        body["query"] = {"queryState": state}
        if sort:
            body["query"]["sortDefinition"] = {
                "sort": [{"field": field_expr(sort[0]), "direction": sort[1]}], "isDefaultSort": False}
    if objects:
        body["objects"] = objects
    frame = {"title": props(show=lit(bool(title)), **({"text": lit(title)} if title else {}))}
    if alt or title:
        frame["general"] = props(altText=lit(alt or title))
    if kind == "textbox":
        frame["background"] = props(show=lit(False))
        frame["border"] = props(show=lit(False))
    body["visualContainerObjects"] = frame
    body["drillFilterOtherVisuals"] = True
    out = {"$schema": f"{SCHEMA}/visualContainer/2.4.0/schema.json", "name": name,
           "position": {"x": x, "y": y, "z": 0, "width": w, "height": h, "tabOrder": 0}, "visual": body}
    if only:
        out["filterConfig"] = {"filters": [{"name": f"{name}_filter", "field": field_expr(only[0]),
                                            "type": "Categorical", "filter": in_filter(*only),
                                            "howCreated": "User"}]}
    return out


def heading(name, title, subtitle):
    def run(text, size, weight, ink):
        return {"textRuns": [{"value": text, "textStyle": {"fontSize": size, "fontWeight": weight, "color": ink}}]}
    paragraphs = [run(title, "20pt", "bold", INK), run(subtitle, "10pt", "normal", MUTED)]
    return visual(name, "textbox", (20, 10, 640, 66),
                  objects={"general": [{"properties": {"paragraphs": paragraphs}}]}, alt=title)


def slicer(name, field, x, w, value=None, single=False, sort=None):
    """With single, one value is always picked: Power BI falls back to the first in the list."""
    objects = {"data": props(mode=lit("Dropdown")),
               "header": props(show=lit(True), text=lit(field[3] or field[2])),
               "selection": props(strictSingleSelect=lit(single))}
    if value is not None:
        objects["general"] = props(filter={"filter": in_filter(field, value)})
    return visual(name, "slicer", (x, 8, w, 68), {"Values": [field]}, sort=(field, sort) if sort else None,
                  objects=objects, alt=f"Filter by {field[3] or field[2]}")


def cards(prefix, fields, y=84, h=78):
    gap, width = 12, (1240 - 12 * (len(fields) - 1)) / len(fields)
    objects = {"labels": props(fontSize=lit(18), color=colour(INK), labelDisplayUnits=lit(1)),
               "categoryLabels": props(show=lit(True), fontSize=lit(10), color=colour(MUTED))}
    return [visual(f"{prefix}_card{i + 1}", "card", (round(20 + i * (width + gap)), y, round(width), h),
                   {"Values": [f]}, objects=objects, alt=f[3] or f[2]) for i, f in enumerate(fields)]


def by_compound():
    """Fixed colours: the ones Pirelli paints on each compound (grey stands in for the white Hard)."""
    left = {"Column": {"Expression": {"SourceRef": {"Entity": "Compound"}}, "Property": "Compound"}}
    return [{"properties": {"fill": colour(shade)},
             "selector": {"data": [{"scopeId": {"Comparison": {
                 "ComparisonKind": 0, "Left": left, "Right": {"Literal": {"Value": f"'{name}'"}}}}}]}}
            for name, shade in COMPOUND_COLOURS.items()]


def axes(x=None, y=None, **extra):
    """Name an axis with text, or hide its title with None."""
    return {"categoryAxis": props(showAxisTitle=lit(bool(x)), **({"titleText": lit(x)} if x else {})),
            "valueAxis": props(showAxisTitle=lit(bool(y)), **({"titleText": lit(y)} if y else {})), **extra}


def bars(**extra):
    """Horizontal bars: thin rows so more fit without scrolling, and room for full driver names."""
    return {"categoryAxis": props(showAxisTitle=lit(False), preferredCategoryWidth=lit(20),
                                  maxMarginFactor={"expr": {"Literal": {"Value": "45L"}}}), **extra}


def scatter_axes(x, y, y_end=None):
    """Start the value axis at zero (and end it at y_end) so bubbles are not cut off at the edge."""
    out = axes(x, y)
    out["valueAxis"][0]["properties"]["start"] = lit(0)
    if y_end:
        out["valueAxis"][0]["properties"]["end"] = lit(y_end)
    return out


# Labels carry exact values (display units 1 = none), so the value axis is hidden.
LABELS = {"labels": props(show=lit(True), labelDisplayUnits=lit(1)), "valueAxis": props(show=lit(False))}
PLAIN_TABLE = {"total": props(totals=lit(False))}

YEAR, DECADE = col("Season", "Year"), col("Season", "Decade")
DRIVER, TEAM = col("Driver", "Driver"), col("Constructor", "Constructor", "Team")
RACE, GP = col("Race", "Race"), col("Race", "Grand Prix")
COMPOUND = col("Compound", "Compound")
DRY = (col("Compound", "Tyre Type"), "Dry")


def pages():
    r = lambda name, label=None: mea("Results", name, label)
    s = lambda name, label=None: mea("Stints", name, label)
    season = [
        heading("season_title", "Season overview", "Who won, and how the title was decided. Right-click a race to drill through to its detail"),
        slicer("season_year", YEAR, 1080, 180, 2026, single=True, sort="Descending"),
        *cards("season", [mea("Driver Season", "Season Shown", "Season"), mea("Driver Season", "Champion"), mea("Driver Season", "Title Margin", "Title margin (points)"),
                          r("Season Races", "Races"), r("Season Winners", "Different winners")]),
        visual("season_points", "clusteredBarChart", (20, 174, 400, 260),
               {"Category": [DRIVER], "Y": [mea("Driver Season", "Top 10 Points", "Points")]},
               "Championship points, top 10 drivers", (mea("Driver Season", "Top 10 Points"), "Descending"),
               bars(**LABELS)),
        visual("season_teams", "clusteredBarChart", (20, 446, 400, 260),
               {"Category": [TEAM], "Y": [mea("Constructor Season", "Constructor Points", "Points")]},
               "Constructors' championship points",
               (mea("Constructor Season", "Constructor Points"), "Descending"), bars(**LABELS)),
        visual("season_race", "lineChart", (432, 174, 420, 532),
               {"Category": [col("Race", "Round")], "Series": [DRIVER],
                "Y": [mea("Round Standings", "Title Race Points", "Points")]},
               "Points after each round, top five", (col("Race", "Round"), "Ascending"), axes("Round", "Points")),
        visual("season_rounds", "tableEx", (864, 174, 396, 532),
               {"Values": [RACE, r("Season Pole Sitter", "Pole"), r("Season Race Winner", "Winner")]},
               "Pole and winner by race", (RACE, "Ascending"), PLAIN_TABLE),
    ]
    careers = [
        heading("careers_title", "Driver careers", "Rates per start, for drivers with at least 30 starts in view"),
        slicer("careers_metric", col("Metric", "Metric"), 700, 180, "Win rate", single=True),
        slicer("careers_nation", col("Driver", "Nationality"), 890, 180),
        slicer("careers_decade", DECADE, 1080, 180),
        *cards("careers", [r("Drivers"), r("Races"), r("Different Winners", "Race winners"),
                           mea("Driver Season", "Different Champions", "World champions")]),
        visual("careers_rate", "clusteredBarChart", (20, 174, 400, 532),
               {"Category": [DRIVER], "Y": [r("Top 15 Rate", "Rate")]}, "Selected rate, top 15 drivers",
               (r("Top 15 Rate"), "Descending"), bars(**LABELS)),
        visual("careers_titles", "clusteredBarChart", (432, 174, 408, 260),
               {"Category": [col("Driver", "Nationality"), DRIVER], "Y": [mea("Driver Season", "Titles")]},
               "Titles by nationality (drill down for drivers)", (mea("Driver Season", "Titles"), "Descending"),
               bars(**LABELS)),
        visual("careers_scatter", "scatterChart", (852, 174, 408, 260),
               {"Category": [DRIVER], "X": [r("Seasons Raced", "Seasons")], "Y": [mea("Driver Season", "Titles")],
                "Size": [r("Wins")]}, "World champions: titles against seasons raced, sized by wins",
               objects=scatter_axes("Seasons raced", "Titles", 8)),
        visual("careers_table", "tableEx", (432, 446, 828, 260),
               {"Values": [DRIVER, col("Driver", "Nationality"), r("Seasons Raced", "Seasons"), r("Starts"), r("Wins"),
                           r("Podiums"), r("Poles"), mea("Driver Season", "Titles"), r("Win Rate", "Win rate"),
                           r("Points per Start", "Points per start")]},
               "Career record", (r("Wins"), "Descending"), PLAIN_TABLE),
    ]
    poles = [
        heading("poles_title", "Poles and grid", "What a good Saturday is worth on Sunday"),
        slicer("poles_driver", DRIVER, 890, 180),
        slicer("poles_decade", DECADE, 1080, 180, "2020s"),
        *cards("poles", [r("Poles"), r("Wins from Pole", "Wins from pole"), r("Pole Conversion", "Pole conversion"),
                         r("Retirement Rate", "Retirement rate")]),
        visual("poles_top", "clusteredBarChart", (20, 174, 400, 260),
               {"Category": [DRIVER], "Y": [r("Top 10 Poles", "Poles")]}, "Most poles, top 10 drivers",
               (r("Top 10 Poles"), "Descending"), bars(**LABELS)),
        visual("poles_trend", "clusteredColumnChart", (432, 174, 828, 260),
               {"Category": [DECADE, YEAR], "Y": [r("Pole Conversion", "Pole conversion")]},
               "Poles turned into wins, all decades (drill down for years)", (DECADE, "Ascending"), axes(**LABELS)),
        visual("poles_grid", "clusteredColumnChart", (20, 446, 614, 260),
               {"Category": [col("Results", "Grid")], "Y": [r("Win Rate", "Win rate")]},
               "Win rate by starting place", (col("Results", "Grid"), "Ascending"), axes("Starting place")),
        visual("poles_scatter", "scatterChart", (646, 446, 614, 260),
               {"Category": [DRIVER], "X": [r("Average Grid (30+ Starts)", "Average grid")],
                "Y": [r("Average Finish (30+ Starts)", "Average finish")], "Size": [r("Wins")]},
               "Average grid against average finish, sized by wins",
               objects=scatter_axes("Average grid", "Average finish")),
    ]
    tyres = [
        heading("tyres_title", "Tyres and stints", "Race stints since 2019. Degradation covers dry tyres only"),
        slicer("tyres_driver", DRIVER, 700, 180),
        slicer("tyres_gp", GP, 890, 180),
        slicer("tyres_year", YEAR, 1080, 180, 2026, sort="Descending"),
        *cards("tyres", [s("Stint Count", "Stints"), s("Average Stint Length", "Average stint (laps)"),
                         s("Tyre Degradation", "Degradation (s per lap)"),
                         s("Average Track Temp", "Average track temp (°C)")]),
        visual("tyres_age", "lineChart", (20, 174, 614, 260),
               {"Category": [col("Tyre Age", "Lap of Stint")], "Series": [COMPOUND],
                "Y": [mea("Tyre Age", "Time Lost to Tyre Age", "Seconds lost")]},
               "Pace lost as tyres age, seconds against the start of the stint",
               (col("Tyre Age", "Lap of Stint"), "Ascending"),
               axes("Lap of stint", "Seconds lost", dataPoint=by_compound())),
        visual("tyres_share", "hundredPercentStackedColumnChart", (646, 174, 614, 260),
               {"Category": [YEAR], "Series": [COMPOUND], "Y": [s("Tyre Laps", "Laps")]},
               "Share of race laps by compound, all seasons since 2019", (YEAR, "Ascending"),
               {**axes(dataPoint=by_compound()), "categoryAxis": props(axisType=lit("Categorical"), showAxisTitle=lit(False))}),
        visual("tyres_length", "clusteredColumnChart", (20, 446, 301, 260),
               {"Category": [COMPOUND], "Y": [s("Average Stint Length", "Average laps")]},
               "Average stint length, laps", (COMPOUND, "Ascending"), axes(**LABELS), DRY),
        visual("tyres_deg", "clusteredColumnChart", (333, 446, 301, 260),
               {"Category": [COMPOUND], "Y": [s("Tyre Degradation", "Seconds per lap")]},
               "Degradation, seconds per lap", (COMPOUND, "Ascending"), axes(**LABELS), DRY),
        visual("tyres_temp", "scatterChart", (646, 446, 614, 260),
               {"Category": [RACE], "Series": [COMPOUND], "X": [s("Average Track Temp", "Track temp")],
                "Y": [s("Average Stint Length", "Average laps")]},
               "Track temperature against stint length, one dot per race and compound",
               objects=axes("Track temperature (°C)", "Average stint (laps)", dataPoint=by_compound()), only=DRY),
    ]
    race = [
        heading("race_title", "Race detail",
                "Right-click a race on the Season page and drill through, or change it in the Filters pane"),
        *cards("race", [r("Selected Race", "Race"), r("Race Winner", "Winner"), r("Pole Sitter", "Pole"),
                        s("Average Track Temp", "Average track temp (°C)")]),
        visual("race_results", "tableEx", (20, 174, 630, 532),
               {"Values": [col("Results", "Race Order", "Order"), DRIVER, TEAM, col("Results", "Result"),
                           r("Grid Position", "Grid"), r("Places Gained", "Gained"), r("Total Race Points", "Points"),
                           s("Tyre Strategy", "Tyres (laps)")]},
               "Classification and tyre strategy", (col("Results", "Race Order"), "Ascending"), PLAIN_TABLE),
        visual("race_tyres", "barChart", (662, 174, 598, 532),
               {"Category": [DRIVER], "Series": [COMPOUND], "Y": [s("Tyre Laps", "Laps")]},
               "Laps by compound", (s("Tyre Laps"), "Descending"), bars(dataPoint=by_compound())),
    ]
    all_years = [{"source": "tyres_year", "target": "tyres_share", "type": "NoFilter"}]
    all_decades = [{"source": "poles_decade", "target": "poles_trend", "type": "NoFilter"}]
    return [("season", "Season", season, None), ("careers", "Drivers", careers, None),
            ("poles", "Poles and grid", poles, all_decades), ("tyres", "Tyres and stints", tyres, all_years),
            ("race", "Race detail", race, None)]


THEME = {
    "name": "F1 Analytics",
    "dataColors": ["#257DE0", "#F47230", "#00B894", "#F2A600", "#EE7FAC", "#008A17", "#6A4CE2", "#D5281E"],
    "background": "#FFFFFF", "foreground": INK, "tableAccent": ACCENT,
    "textClasses": {"title": {"fontFace": "Segoe UI Semibold", "fontSize": 11, "color": INK},
                    "label": {"fontFace": "Segoe UI", "fontSize": 9, "color": MUTED}},
    "visualStyles": {"*": {"*": {
        "background": [{"show": True, "color": {"solid": {"color": "#FFFFFF"}}, "transparency": 0}],
        "border": [{"show": True, "color": {"solid": {"color": LINE}}, "radius": 6}],
    }}},
}


def dump(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_report(folder: Path, theme_folder: Path, default_race: str):
    definition = folder / "definition"
    spec = pages()
    dump(definition / "version.json",
         {"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    dump(definition / "pages" / "pages.json",
         {"$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json", "pageOrder": [p[0] for p in spec],
          "activePageName": spec[0][0]})
    imported = {"visual": "1.8.95", "report": "2.0.95", "page": "1.3.95"}
    dump(definition / "report.json", {
        "$schema": f"{SCHEMA}/report/3.0.0/schema.json",
        "themeCollection": {
            "baseTheme": {"name": "CY24SU10", "reportVersionAtImport": imported, "type": "SharedResources"},
            "customTheme": {"name": "F1Analytics.json", "reportVersionAtImport": imported,
                            "type": "RegisteredResources"}},
        "resourcePackages": [
            {"name": "SharedResources", "type": "SharedResources",
             "items": [{"name": "CY24SU10", "path": "BaseThemes/CY24SU10.json", "type": "BaseTheme"}]},
            {"name": "RegisteredResources", "type": "RegisteredResources",
             "items": [{"name": "F1Analytics.json", "path": "F1Analytics.json", "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True}})
    base = folder / "StaticResources" / "SharedResources" / "BaseThemes"
    base.mkdir(parents=True, exist_ok=True)
    shutil.copy(theme_folder / "CY24SU10.json", base / "CY24SU10.json")
    dump(folder / "StaticResources" / "RegisteredResources" / "F1Analytics.json", THEME)

    for name, title, visuals, interactions in spec:
        page = {"$schema": f"{SCHEMA}/page/2.0.0/schema.json", "name": name, "displayName": title,
                "displayOption": "FitToPage", "height": 720, "width": 1280,
                "objects": {"background": props(color=colour(PAGE), transparency=lit(0))}}
        if interactions:
            page["visualInteractions"] = interactions
        if name == "race":
            page["type"] = "Drillthrough"
            page["filterConfig"] = {"filters": [
                {"name": "race_drill", "field": field_expr(RACE), "type": "Categorical",
                 "filter": in_filter(RACE, default_race), "howCreated": "Drillthrough"}]}
            page["pageBinding"] = {"name": "race_binding", "type": "Drillthrough", "parameters": [
                {"name": "race_parameter", "boundFilter": "race_drill", "fieldExpr": field_expr(RACE)}]}
        dump(definition / "pages" / name / "page.json", page)
        for order, item in enumerate(visuals):
            item["position"]["z"] = item["position"]["tabOrder"] = order * 1000
            dump(definition / "pages" / name / "visuals" / item["name"] / "visual.json", item)
