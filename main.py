import os
import re
import requests
import pandas as pd
import numpy as np
import io
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

from bs4 import BeautifulSoup
from datetime import timedelta

# ==================================================
# CONFIG
# ==================================================

REPORT_TYPE = os.getenv("REPORT_TYPE", "MB").upper()
REPORT_MODE = os.getenv("REPORT_MODE", "REGION").upper()

# ==================================================
# CONFIG
# ==================================================

URL_MB = "https://xskt.com.vn/xsmb/200-ngay"
URL_MT = "https://xskt.com.vn/xsmt/200-ngay"
URL_MN = "https://xskt.com.vn/xsmn/200-ngay"

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/138.0 Safari/537.36"
}

# ==================================================
# TELEGRAM
# ==================================================

def send_telegram(message):

    url = (
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    )

    print(url)

    r = requests.post(
        url,
        json={
            "chat_id": str(CHAT_ID),
            "text": message,
            "parse_mode": "HTML"
        },
        timeout=30
    )

    print("Status:", r.status_code)
    print("Response:", r.text)
    

def send_telegram_photo(image_buffer, caption):

    url = (
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
    )

    image_buffer.seek(0)

    response = requests.post(
        url,
        data={
            "chat_id": str(CHAT_ID),
            "caption": caption
        },
        files={
            "photo": (
                "group_analysis.png",
                image_buffer,
                "image/png"
            )
        },
        timeout=60
    )

    print("Photo status:", response.status_code)
    print("Photo response:", response.text)
    response.raise_for_status()

    result = response.json()

    if not result.get("ok", False):
        raise RuntimeError(
            f"Telegram photo upload failed: {result}"
        )

# ==================================================
# MB
# ==================================================

def scrape_mb():

    html = requests.get(
        URL_MB,
        headers=HEADERS,
        timeout=30
    ).text

    soup = BeautifulSoup(
        html,
        "html.parser"
    )

    records = []

    tables = soup.find_all(
        "table",
        class_="result"
    )

    for table in tables:

        dock = table.find(
            "i",
            class_="dockq"
        )

        if dock is None:
            continue

        data_url = dock.get(
            "data-url",
            ""
        )

        m = re.search(
            r"(\d{2}-\d{2}-\d{4})",
            data_url
        )

        if not m:
            continue

        draw_date = pd.to_datetime(
            m.group(1),
            format="%d-%m-%Y"
        )

        for em in table.find_all("em"):

            # If an <em> is inside a <p>, its number will be collected
            # from the parent <p> below. Skip it here to avoid counting
            # the same HTML result twice.
            if em.find_parent("p") is not None:
                continue

            number = re.sub(
                r"\D",
                "",
                em.get_text()
            )

            if number:

                records.append([
                    draw_date,
                    "MB",
                    number
                ])

        for p in table.find_all("p"):

            numbers = re.findall(
                r"\d+",
                p.get_text(
                    " ",
                    strip=True
                )
            )

            for number in numbers:

                records.append([
                    draw_date,
                    "MB",
                    number
                ])

    return pd.DataFrame(
        records,
        columns=[
            "Date",
            "Region",
            "Number"
        ]
    )

# ==================================================
# MT / MN
# ==================================================

def scrape_mtmn(
    url,
    region
):

    html = requests.get(
        url,
        headers=HEADERS,
        timeout=30
    ).text

    soup = BeautifulSoup(
        html,
        "html.parser"
    )

    records = []

    tables = soup.find_all(
        "table",
        class_=lambda x:
        x and "tbl-xsmn" in x
    )

    for table in tables:

        dock = table.find(
            "i",
            class_="dockq"
        )

        if dock is None:
            continue

        data_url = dock.get(
            "data-url",
            ""
        )

        m = re.search(
            r"(\d{2}-\d{2}-\d{4})",
            data_url
        )

        if not m:
            continue

        draw_date = pd.to_datetime(
            m.group(1),
            format="%d-%m-%Y"
        )

        rows = table.find_all("tr")

        for row in rows[1:]:

            cells = row.find_all("td")

            if len(cells) < 2:
                continue

            for cell in cells[1:]:

                numbers = re.findall(
                    r"\d+",
                    cell.get_text(
                        "\n",
                        strip=True
                    )
                )

                for number in numbers:

                    records.append([
                        draw_date,
                        region,
                        number
                    ])

    return pd.DataFrame(
        records,
        columns=[
            "Date",
            "Region",
            "Number"
        ]
    )

# ==================================================
# LOAD DATA
# ==================================================

def load_data():

    print("Loading MB...")
    df_mb = scrape_mb()

    print("Loading MT...")
    df_mt = scrape_mtmn(
        URL_MT,
        "MT"
    )

    print("Loading MN...")
    df_mn = scrape_mtmn(
        URL_MN,
        "MN"
    )

    df = pd.concat(
        [
            df_mb,
            df_mt,
            df_mn
        ],
        ignore_index=True
    )

    df["Date"] = pd.to_datetime(
        df["Date"]
    )

    df["Number"] = (
        df["Number"]
        .astype(str)
    )

    df = (
        df
        .dropna()
        # Keep duplicate numbers: each prize occurrence must be counted.
        .sort_values(
            [
                "Date",
                "Region"
            ]
        )
        .reset_index(drop=True)
    )

    print(
        "Rows:",
        len(df)
    )

    print(
        "Dates:",
        df["Date"].nunique()
    )

    return (
    df,
    df_mb,
    df_mt,
    df_mn
    )

# ==================================================
# CURRENT DRAW DATE
# ==================================================

def get_current_draw_date():

    now = pd.Timestamp.now()

    # Trước 19h vẫn coi là kỳ hôm qua
    if now.hour < 19:
        return (
            now.normalize()
            - pd.Timedelta(days=1)
        )

    return now.normalize()

# ==================================================
# PREPARE
# ==================================================

def prepare_data(df):

    df = df.copy()

    df["Number2D"] = (
        df["Number"]
        .astype(str)
        .str[-2:]
        .str.zfill(2)
    )

    df["Number3D"] = (
        df["Number"]
        .astype(str)
        .str[-3:]
        .str.zfill(3)
    )

    df["Head"] = (
        df["Number3D"]
        .str[0]
    )

    return df

# ==================================================
# OUTPUT 1
# TOP 10 
# ==================================================

def build_missing_report(df):

    today = get_current_draw_date()
    
    all_2d = [
        f"{i:02}"
        for i in range(100)
    ]

    result = []

    for num in all_2d:

        temp = df[
            df["Number2D"] == num
        ].copy()

        if temp.empty:

            last_date = pd.NaT

            last_region = ""

            missing_days = 9999

        else:

            last_date = (
                temp["Date"]
                .max()
            )

            last_regions = (
                temp[
                    temp["Date"]
                    == last_date
                ]["Region"]
                .drop_duplicates()
                .sort_values()
                .tolist()
            )

            last_region = ",".join(
                last_regions
            )

            missing_days = (
                today
                -
                last_date.normalize()
            ).days

        result.append([
            num,
            last_date,
            last_region,
            missing_days
        ])

    df_missing = pd.DataFrame(
        result,
        columns=[
            "Number2D",
            "LastDate",
            "LastRegion",
            "MissingDays"
        ]
    )

    df_missing = (
        df_missing
        .sort_values(
            "MissingDays",
            ascending=False
        )
        .reset_index(drop=True)
    )

    df_missing.insert(
        0,
        "Rank",
        range(
            1,
            len(df_missing) + 1
        )
    )

    return df_missing

# ==================================================
# GROUP ANALYSIS / CHART BUILDERS
# ==================================================

WEEKDAY_NAMES = {
    0: "Thứ 2",
    1: "Thứ 3",
    2: "Thứ 4",
    3: "Thứ 5",
    4: "Thứ 6",
    5: "Thứ 7",
    6: "Chủ Nhật"
}


def build_group_chart(
    region_df,
    region_name,
    dataset_date,
    weekday_today,
    digit_type
):
    """Build a clustered column chart with occurrence labels.

    Every scraped prize result is counted as one occurrence.
    Repeated identical numbers are counted repeatedly.
    """

    if digit_type == 2:
        number_column = "Number2D"
        group_size = 10
        chart_title = f"Thống kê 2 số | {region_name}"
        group_labels = [
            f"{i * 10:02d}-{i * 10 + 9:02d}"
            for i in range(10)
        ]
        file_name = "group_analysis_2_digits.png"

    elif digit_type == 3:
        number_column = "Number3D"
        group_size = 100
        chart_title = f"Thống kê 3 số | {region_name}"
        group_labels = [
            f"{i * 100:03d}-{i * 100 + 99:03d}"
            for i in range(10)
        ]
        file_name = "group_analysis_3_digits.png"

    else:
        raise ValueError("digit_type must be 2 or 3")

    if region_df.empty:
        raise ValueError(
            f"No source data available for region {region_name}"
        )

    dataset_date = pd.Timestamp(dataset_date).normalize()
    start_date = dataset_date - pd.Timedelta(days=29)

    # The 30-day window ends on the latest available draw date.
    date_series = pd.to_datetime(region_df["Date"]).dt.normalize()

    window_df = region_df.loc[
        (date_series >= start_date)
        & (date_series <= dataset_date)
    ].copy()

    # Number3D must come from a source prize with at least three digits.
    # This excludes two-digit prizes that prepare_data left-padded to 0xx.
    if digit_type == 3:
        source_digit_count = (
            window_df["Number"].astype(str)
            .str.replace(r"\D", "", regex=True)
            .str.len()
        )
        window_df = window_df.loc[source_digit_count >= 3].copy()

    window_df["_DrawDate"] = pd.to_datetime(
        window_df["Date"]
    ).dt.normalize()

    numeric_numbers = pd.to_numeric(
        window_df[number_column].astype(str),
        errors="coerce"
    )

    window_df["_Group"] = numeric_numbers // group_size
    window_df = window_df.dropna(subset=["_Group"])
    window_df["_Group"] = window_df["_Group"].astype(int)

    # Count every occurrence, including repeated numbers on the same day.
    all_30d = (
        window_df.groupby("_Group")
        .size()
        .reindex(range(10), fill_value=0)
    )

    same_day_df = window_df.loc[
        window_df["_DrawDate"].dt.day_of_week == weekday_today
    ]

    same_day_30d = (
        same_day_df.groupby("_Group")
        .size()
        .reindex(range(10), fill_value=0)
    )

    x_positions = list(range(10))
    bar_width = 0.38

    fig, ax = plt.subplots(figsize=(12, 6), dpi=180)

    bars_all = ax.bar(
        [x - bar_width / 2 for x in x_positions],
        all_30d.values,
        width=bar_width,
        label="30D gần nhất",
        color="#3478B8"
    )

    bars_same_day = ax.bar(
        [x + bar_width / 2 for x in x_positions],
        same_day_30d.values,
        width=bar_width,
        label=f"{WEEKDAY_NAMES[weekday_today]} - 30D gần nhất",
        color="#E59A3A"
    )

    # Display the occurrence count above every column.
    ax.bar_label(
        bars_all,
        labels=[str(int(value)) for value in all_30d.values],
        padding=2,
        fontsize=8
    )

    ax.bar_label(
        bars_same_day,
        labels=[str(int(value)) for value in same_day_30d.values],
        padding=2,
        fontsize=8
    )

    ax.set_title(
        chart_title,
        fontsize=15,
        fontweight="bold",
        pad=18
    )
    ax.set_xlabel("Nhóm", fontsize=11)
    ax.set_ylabel("Số lần xuất hiện", fontsize=11)
    ax.set_xticks(x_positions)
    ax.set_xticklabels(group_labels, rotation=0, fontsize=9)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.grid(axis="y", linestyle="--", alpha=0.3)
    ax.set_axisbelow(True)
    ax.legend(loc="upper right", frameon=False)

    # Leave enough room above columns for their value labels.
    max_value = max(
        int(all_30d.max()),
        int(same_day_30d.max()),
        1
    )
    ax.set_ylim(0, max_value * 1.18 + 1)

    fig.text(
        0.5,
        0.01,
        (
            f"30 ngày: {start_date:%d/%m/%Y} - "
            f"{dataset_date:%d/%m/%Y}"
        ),
        ha="center",
        fontsize=9
    )

    fig.tight_layout(rect=[0, 0.04, 1, 1])

    image_buffer = io.BytesIO()
    fig.savefig(
        image_buffer,
        format="png",
        bbox_inches="tight"
    )
    plt.close(fig)
    image_buffer.seek(0)

    return image_buffer, file_name



def _group_number(number):
    """Return the 00-09 ... 90-99 group index for a two-digit number."""
    value = str(number).zfill(2)[-2:]
    return int(value) // 10


def _format_group_lines(data, title_prefix):
    """Format all ten groups, including groups with no occurrences."""
    lines = [title_prefix]
    for group_idx in range(10):
        start = group_idx * 10
        end = start + 9
        counts = (
            data.loc[data["Number2D"].map(_group_number) == group_idx,
                     "Number2D"]
            .value_counts()
            .sort_index()
        )
        number_text = ", ".join(
            f"{number} ({int(count)})" for number, count in counts.items()
        )
        if not number_text:
            number_text = "Không có"
        lines.append(f"<b>Nhóm {start:02d}-{end:02d}</b>: {number_text}")
    return lines


def build_region_last3days_report(region_df, region_name):
    """Count every 2D occurrence over the last 3 completed draw dates."""
    today = pd.Timestamp.now().normalize()
    dated = region_df.copy()
    dated["_Date"] = pd.to_datetime(dated["Date"]).dt.normalize()
    completed = dated.loc[dated["_Date"] < today]
    dates = sorted(completed["_Date"].dropna().unique())[-3:]
    if len(dates) < 3:
        raise ValueError(
            f"{region_name}: cần đủ 3 ngày xổ số đã hoàn tất, hiện có {len(dates)} ngày"
        )
    selected = completed.loc[completed["_Date"].isin(dates)].copy()
    selected["Number2D"] = selected["Number"].astype(str).str[-2:].str.zfill(2)
    date_text = ", ".join(pd.Timestamp(d).strftime("%d/%m") for d in dates)
    lines = [
        f"📊 <b>THỐNG KÊ {region_name} - 2 SỐ</b>",
        f"3 ngày xổ số gần nhất (đã hoàn tất): {date_text}",
        "Mỗi kết quả giải được tính là một lần xuất hiện.",
        ""
    ]
    lines.extend(_format_group_lines(selected, ""))
    return "\n".join(line for line in lines if line is not None)


def build_total_weekday_report(df, weekday_today):
    """Compare the current calendar date with the same weekday last week.

    Regions without records on either comparison date are excluded from both
    sides, so the comparison uses the same regional coverage.
    """
    work = df.copy()
    work["_Date"] = pd.to_datetime(work["Date"]).dt.normalize()
    work["Number2D"] = (
        work["Number"].astype(str).str[-2:].str.zfill(2)
    )

    # Use Vietnam's current calendar date, not get_current_draw_date().
    # get_current_draw_date() intentionally shifts to yesterday before 19:00,
    # which is unsuitable for this report's requested date anchor.
    current_date = (
        pd.Timestamp.now(tz="Asia/Ho_Chi_Minh")
        .normalize()
        .tz_localize(None)
    )
    previous_date = current_date - pd.Timedelta(days=7)

    expected_regions = ["MB", "MT", "MN"]
    current_all = work.loc[work["_Date"] == current_date].copy()
    previous_all = work.loc[work["_Date"] == previous_date].copy()

    current_regions = [
        region for region in expected_regions
        if not current_all.loc[current_all["Region"] == region].empty
    ]
    previous_regions = [
        region for region in expected_regions
        if not previous_all.loc[previous_all["Region"] == region].empty
    ]

    # Compare only regions that have data on BOTH dates. This avoids
    # interpreting a missing region as zero and keeps the comparison fair.
    comparable_regions = [
        region for region in expected_regions
        if region in current_regions and region in previous_regions
    ]

    lines = [
        f"📊 <b>THỐNG KÊ TỔNG - 2 SỐ | {WEEKDAY_NAMES[weekday_today].upper()}</b>",
        f"Ngày thống kê: {current_date:%d/%m/%Y}",
        f"So sánh với: {previous_date:%d/%m/%Y}",
        "Miền có dữ liệu ngày thống kê: " + (", ".join(current_regions) or "Chưa có"),
        "Miền có dữ liệu ngày tuần trước: " + (", ".join(previous_regions) or "Chưa có"),
    ]

    if not comparable_regions:
        lines.extend([
            "Miền được dùng để so sánh: Không có",
            "Chưa có miền nào có dữ liệu ở cả hai ngày; chưa thể tính tăng/giảm.",
        ])
        return "\n".join(lines)

    lines.append(
        "Miền được dùng để so sánh: " + ", ".join(comparable_regions)
    )
    excluded = [
        region for region in expected_regions
        if region not in comparable_regions
    ]
    if excluded:
        lines.append(
            "Miền bỏ qua do thiếu dữ liệu ở một trong hai ngày: "
            + ", ".join(excluded)
        )
    lines.extend([
        "Mỗi kết quả giải được tính là một lần xuất hiện.",
        ""
    ])

    current = current_all.loc[
        current_all["Region"].isin(comparable_regions)
    ].copy()
    previous = previous_all.loc[
        previous_all["Region"].isin(comparable_regions)
    ].copy()

    current["_Group"] = current["Number2D"].map(_group_number)
    previous["_Group"] = previous["Number2D"].map(_group_number)

    for group_idx in range(10):
        start, end = group_idx * 10, group_idx * 10 + 9
        current_group = current.loc[current["_Group"] == group_idx]
        previous_group = previous.loc[previous["_Group"] == group_idx]

        current_total = len(current_group)
        previous_total = len(previous_group)
        diff = current_total - previous_total

        if diff > 0:
            change = f"Tăng {diff} lần"
        elif diff < 0:
            change = f"Giảm {abs(diff)} lần"
        else:
            change = "Không đổi"

        counts = current_group["Number2D"].value_counts().sort_index()
        number_text = ", ".join(
            f"{number} ({int(count)})"
            for number, count in counts.items()
        ) or "Không có"

        lines.append(
            f"<b>Nhóm {start:02d}-{end:02d}</b>: {change} "
            f"so với {WEEKDAY_NAMES[weekday_today].lower()} tuần trước "
            f"({previous_total} → {current_total} lần)"
        )
        lines.append(f"Số đã ra: {number_text}")

    return "\n".join(lines)


def _group_label(number):
    start = (int(str(number).zfill(2)[-2:]) // 10) * 10
    return f"{start:02d}-{start + 9:02d}"


def build_mb_group_order(df, current_date, weekday_today):
    """Rank MB groups using same-weekday counts in the 14/30-day windows."""
    work = df.loc[df["Region"].eq("MB")].copy()
    work["_Date"] = pd.to_datetime(work["Date"]).dt.normalize()
    work["Number2D"] = work["Number"].astype(str).str[-2:].str.zfill(2)
    work["_GroupStart"] = work["Number2D"].str[0].astype(int) * 10
    labels = [f"{i:02d}-{i + 9:02d}" for i in range(0, 100, 10)]
    stats = pd.DataFrame({"group": labels})

    for window in (14, 30):
        start_date = current_date - pd.Timedelta(days=window - 1)
        selected = work.loc[
            work["_Date"].between(start_date, current_date, inclusive="both")
            & work["_Date"].dt.day_of_week.eq(weekday_today)
        ]
        selected_groups = selected["_GroupStart"].map(
            lambda x: f"{int(x):02d}-{int(x) + 9:02d}"
        )
        group_counts = selected_groups.value_counts().reindex(labels, fill_value=0)
        stats[f"count_{window}d"] = stats["group"].map(group_counts).fillna(0).astype(int)
        stats[f"rank_{window}d"] = stats[f"count_{window}d"].rank(
            method="min", ascending=False
        ).astype(int)

    # First: 30-day leader, breaking ties by the 14-day rank.
    first_group = (
        stats.loc[stats["rank_30d"].eq(1)]
        .sort_values(["rank_14d", "group"])
        .iloc[0]["group"]
    )
    # Second: best remaining 14-day leader, breaking ties by the 30-day rank.
    top14_remaining = stats.loc[
        stats["rank_14d"].eq(1) & stats["group"].ne(first_group)
    ].sort_values(["rank_30d", "group"])
    if not top14_remaining.empty:
        second_group = top14_remaining.iloc[0]["group"]
    else:
        second_group = (
            stats.loc[stats["group"].ne(first_group)]
            .sort_values(["rank_14d", "rank_30d", "group"])
            .iloc[0]["group"]
        )

    priority = [first_group, second_group]
    remaining_ties = stats.loc[
        (stats["rank_30d"].eq(1) | stats["rank_14d"].eq(1))
        & ~stats["group"].isin(priority)
    ].sort_values(["rank_30d", "rank_14d", "group"])
    priority += remaining_ties["group"].tolist()
    rest = (
        stats.loc[~stats["group"].isin(priority)]
        .sort_values(["rank_30d", "rank_14d", "group"])["group"]
        .tolist()
    )
    return priority + rest


def build_mb_confirm_rows(df, current_date, group_order):
    """Keep numbers whose Confirm_num_1 occurs twice in MN or MT today."""
    work = df.copy()
    work["_Date"] = pd.to_datetime(work["Date"]).dt.normalize()
    work["Number2D"] = work["Number"].astype(str).str[-2:].str.zfill(2)
    mb = work.loc[work["Region"].eq("MB")]
    cross = work.loc[work["Region"].isin(["MN", "MT"])]
    current_cross = cross.loc[cross["_Date"].eq(current_date)]
    today_counts = {
        region: current_cross.loc[
            current_cross["Region"].eq(region), "Number2D"
        ].value_counts()
        for region in ("MN", "MT")
    }
    group_rank = {group: rank for rank, group in enumerate(group_order)}
    rows = []

    for number in (f"{i:02d}" for i in range(100)):
        dates = sorted(
            mb.loc[mb["Number2D"].eq(number), "_Date"].drop_duplicates(),
            reverse=True,
        )
        gaps = [
            (dates[i - 1] - dates[i]).days
            for i in range(1, min(6, len(dates)))
        ]
        related3_counts = cross.loc[
            cross["_Date"].isin(dates[:3]), "Number2D"
        ].value_counts()
        related3 = sorted(
            related3_counts.items(), key=lambda item: (-item[1], int(item[0]))
        )
        top1_related_3 = related3[0][0] if related3 else None

        related5_counts = cross.loc[
            cross["_Date"].isin(dates[:5]), "Number2D"
        ].value_counts()
        related5 = sorted(
            related5_counts.items(), key=lambda item: (-item[1], int(item[0]))
        )[:3]
        related5_numbers = {item[0] for item in related5}
        confirm = (
            top1_related_3
            if top1_related_3 in related5_numbers
            else "-"
        )
        if confirm == "-":
            continue

        pass_regions = []
        no_appear = []
        for region in ("MN", "MT"):
            count = int(today_counts[region].get(confirm, 0))
            no_appear.append(f"{region}({count})")
            if count >= 2:
                pass_regions.append(region)
        if not pass_regions:
            continue

        group = _group_label(number)
        values = gaps[:5]
        mean_f = int(round(float(np.mean(values)))) if values else pd.NA
        median_f = int(round(float(np.median(values)))) if values else pd.NA
        rows.append({
            "group": group,
            "_group_rank": group_rank[group],
            "number_2d": number,
            "days_since_last": (
                (current_date - dates[0]).days if dates else pd.NA
            ),
            "Mean_f": mean_f,
            "Median_f": median_f,
            "Confirm_num_1": confirm,
            "Pass_confirm_on": ", ".join(pass_regions),
            "No_Appear": ", ".join(no_appear),
        })

    columns = [
        "group", "_group_rank", "number_2d", "days_since_last",
        "Mean_f", "Median_f", "Confirm_num_1",
        "Pass_confirm_on", "No_Appear",
    ]
    return pd.DataFrame(rows, columns=columns).sort_values(
        ["_group_rank", "number_2d"]
    ).reset_index(drop=True)


def build_mb_confirm_message(rows, title):
    lines = [f"<b>{title}</b>"]
    if rows.empty:
        lines.append("Không có số nào thỏa điều kiện.")
        return "\n".join(lines)

    current_group = None
    for _, row in rows.iterrows():
        if row["group"] != current_group:
            current_group = row["group"]
            lines.append(f"\n<b>Nhóm {current_group}</b>")
        mean_text = "-" if pd.isna(row["Mean_f"]) else str(int(row["Mean_f"]))
        median_text = "-" if pd.isna(row["Median_f"]) else str(int(row["Median_f"]))
        days_text = "-" if pd.isna(row["days_since_last"]) else str(int(row["days_since_last"]))
        passed_regions = set(
            region.strip() for region in str(row["Pass_confirm_on"]).split(",")
        )
        appearances = [
            f"{region}({count})"
            for region, count in re.findall(
                r"(MN|MT)\((\d+)\)", str(row["No_Appear"])
            )
            if region in passed_regions
        ]
        confirm_text = str(row["Confirm_num_1"])
        if appearances:
            confirm_text += " - " + ", ".join(appearances)
        lines.append(
            f"<b>{row['number_2d']}</b> | {days_text} days | {confirm_text}"
        )
        lines.append(
            f"Mean: {mean_text} days | Median: {median_text} days"
        )
    message = "\n".join(lines)
    if len(message) > 4000:
        raise ValueError(f"{title} vượt giới hạn Telegram 4000 ký tự ({len(message)}).")
    return message


def main():

    print("Loading data...")
    df, df_mb, df_mt, df_mn = load_data()
    df = prepare_data(df)

# Kiểm tra phép tính cho số MB 48
check_number = "48"

check = df.copy()
check["_Date"] = pd.to_datetime(check["Date"]).dt.normalize()
check["Number2D"] = (
    check["Number"].astype(str).str[-2:].str.zfill(2)
)

current_date = (
    pd.Timestamp.now(tz="Asia/Ho_Chi_Minh")
    .normalize()
    .tz_localize(None)
)

# Tìm tối đa 5 ngày MB gần nhất mà số 48 xuất hiện.
mb_dates_48 = sorted(
    check.loc[
        check["Region"].eq("MB")
        & check["Number2D"].eq(check_number),
        "_Date"
    ].drop_duplicates(),
    reverse=True
)

print(f"MB {check_number}: các ngày xuất hiện gần nhất")
for rank, draw_date in enumerate(mb_dates_48[:5], start=1):
    print(f"  Lần {rank}: {draw_date:%Y-%m-%d}")

# Tính top1_related_3 từ MN và MT trong 3 ngày MB gần nhất.
cross = check.loc[check["Region"].isin(["MN", "MT"])]

recent_cross_3 = cross.loc[
    cross["_Date"].isin(mb_dates_48[:3])
]

related_counts_3 = recent_cross_3["Number2D"].value_counts()
top_related_3 = sorted(
    related_counts_3.items(),
    key=lambda item: (-item[1], int(item[0]))
)

print("\nSố MN/MT xuất hiện trong 3 ngày MB gần nhất:")
if top_related_3:
    print(
        pd.DataFrame(
            top_related_3,
            columns=["number_2d", "count"]
        ).to_string(index=False)
    )
    top1_related_3 = top_related_3[0][0]
else:
    top1_related_3 = None
    print("Không có dữ liệu MN/MT trong các ngày đó.")

# Tính Top 3 số MN/MT trong 5 ngày MB gần nhất.
recent_cross_5 = cross.loc[
    cross["_Date"].isin(mb_dates_48[:5])
]

related_counts_5 = recent_cross_5["Number2D"].value_counts()
top3_related_5 = {
    number
    for number, _ in sorted(
        related_counts_5.items(),
        key=lambda item: (-item[1], int(item[0]))
    )[:3]
}

# Confirm_num_1 là top1_related_3 nếu nằm trong Top 3 của related_5.
confirm_num_1 = (
    top1_related_3
    if top1_related_3 in top3_related_5
    else "-"
)

print(f"\ntop1_related_3: {top1_related_3 or '-'}")
print(f"Top 3 related_5: {sorted(top3_related_5, key=int)}")
print(f"Confirm_num_1: {confirm_num_1}")

# Kiểm tra số lần Confirm_num_1 xuất hiện ở MN và MT ngày hiện tại.
if confirm_num_1 != "-":
    today_cross = cross.loc[
        cross["_Date"].eq(current_date)
    ]

    print(f"\nSố lần {confirm_num_1} xuất hiện ngày {current_date:%Y-%m-%d}:")
    for region in ("MN", "MT"):
        count = int(
            today_cross.loc[
                today_cross["Region"].eq(region),
                "Number2D"
            ].value_counts().get(confirm_num_1, 0)
        )
        status = "Đạt điều kiện" if count >= 2 else "Chưa đạt điều kiện"
        print(f"  {region}: {count} lần — {status}")

    # MB workflow: two filtered text messages and one 3D grouped-column chart.
    # MN/MT are inputs for confirmation; this branch only runs for REPORT_TYPE=MB.
    if REPORT_TYPE == "MB":
        current_date = (
            pd.Timestamp.now(tz="Asia/Ho_Chi_Minh")
            .normalize()
            .tz_localize(None)
        )
        weekday_today = current_date.day_of_week
        group_order = build_mb_group_order(df, current_date, weekday_today)
        ranked = build_mb_confirm_rows(df, current_date, group_order)

        top_two = set(group_order[:2])
        first_rows = ranked.loc[ranked["group"].isin(top_two)].copy()
        remaining_rows = ranked.loc[~ranked["group"].isin(top_two)].copy()

        send_telegram(build_mb_confirm_message(
            first_rows,
            f"📊 MB | 2 nhóm đầu | {WEEKDAY_NAMES[weekday_today]} | {current_date:%d/%m/%Y}",
        ))
        send_telegram(build_mb_confirm_message(
            remaining_rows,
            f"📊 MB | Các nhóm còn lại | {WEEKDAY_NAMES[weekday_today]} | {current_date:%d/%m/%Y}",
        ))

        mb_region = df.loc[df["Region"].eq("MB")].copy()
        chart, _ = build_group_chart(
            mb_region, "MB", current_date, weekday_today, digit_type=3
        )
        send_telegram_photo(
            chart,
            f"📊 MB | Nhóm number_3d trong 30 ngày đến {current_date:%d/%m/%Y}",
        )
        chart.close()
        print("Completed MB report: two text messages and one number_3d chart.")
        return

    print("Building Missing Report...")
    df_top10_missing = build_missing_report(df)
    df_top10_missing_alert = (
        df_top10_missing[df_top10_missing["MissingDays"] >= 3]
        .reset_index(drop=True)
    )

    weekday_today = pd.Timestamp.now(tz="Asia/Ho_Chi_Minh").day_of_week
    weekday_name = WEEKDAY_NAMES[weekday_today]
    print(f"REPORT_MODE = {REPORT_MODE}")
    print(f"REPORT_TYPE = {REPORT_TYPE}")
    print(f"Current weekday = {weekday_name}")

    # OUTPUT 1 remains unchanged in purpose and continues to use the full dataset.
    if df_top10_missing_alert.empty:
        print("No number missing >= 3 days. Skip Missing Number message.")
    else:
        dataset_date = pd.to_datetime(df["Date"]).max().normalize()
        msg_missing = (
            "🎯 MISSING NUMBER >= 3 DAYs\n\n"
            f"📅 Dữ liệu mới nhất vào : {dataset_date:%d/%m/%Y}\n\n"
        )
        for _, row in df_top10_missing_alert.iterrows():
            msg_missing += (
                f"{row['Number2D']} | {row['MissingDays']} ngay | "
                f"{row['LastRegion']}\n"
            )
        print(msg_missing)
        send_telegram(msg_missing)

    # Every regional workflow sends BOTH:
    # 1) its own region report and charts;
    # 2) the cross-region total report (MB + MT + MN).
    # This intentionally follows the selected "Approach A", so running
    # all three regional workflows will send the total report three times.

    if REPORT_TYPE not in {"MB", "MT", "MN"}:
        raise ValueError("REPORT_TYPE must be MB, MT or MN")

    region_df = df.loc[df["Region"] == REPORT_TYPE].copy()
    if region_df.empty:
        raise ValueError(f"No scraped data found for REPORT_TYPE={REPORT_TYPE}")

    print(f"Building {REPORT_TYPE} regional report...")
    region_message = build_region_last3days_report(region_df, REPORT_TYPE)
    print(region_message)
    send_telegram(region_message)

    dataset_date = region_df["Date"].max().normalize()
    for digit_type in (2, 3):
        print(f"Building {digit_type}-digit Group Analysis chart...")
        chart, file_name = build_group_chart(
            region_df,
            REPORT_TYPE,
            dataset_date,
            weekday_today,
            digit_type=digit_type
        )
        caption = (
            f"📊 {REPORT_TYPE}-Thống kê nhóm {digit_type} trong 30D\n"
            f"Dữ liệu đến: {dataset_date:%d/%m/%Y}"
        )
        print(f"Sending {file_name}...")
        send_telegram_photo(chart, caption)
        chart.close()

    # Total report is appended to every MB/MT/MN workflow run.
    print("Building cross-region total weekday report...")
    total_message = build_total_weekday_report(df, weekday_today)
    print(total_message)
    send_telegram(total_message)

    print("Completed.")


# ==================================================
# SCRAPE STATUS MESSAGE
# ==================================================

def build_scrape_status_message(
    df_mb,
    df_mt,
    df_mn
):

    run_time = (
        pd.Timestamp.now()
        .strftime("%d/%m/%Y %H:%M")
    )

    expected_records = {
        "MB": 27,
        "MT": 54,
        "MN": 54
    }

    draw_date = get_current_draw_date()

    msg = ""

    msg += (
        "🛰 SCRAPE STATUS\n\n"
    )

    msg += (
        f"Run Time : {run_time}\n"
    )

    raw_data = {
        "MB": df_mb,
        "MT": df_mt,
        "MN": df_mn
    }

    for region, region_df in raw_data.items():

        latest_date = (
            region_df["Date"]
            .max()
            .normalize()
        )

        records = (
            region_df[
                region_df["Date"]
                == latest_date
            ]
            .shape[0]
        )

        expected = (
            expected_records[region]
        )

        if latest_date < draw_date:

            status = "⏳ Waiting"

        elif records < expected:

            status = "⚠ Partial"

        else:

            status = "✅ Updated"

        msg += (
            f"{region}\n"
        )

        msg += (
            f"Status      : {status}\n"
        )

        msg += (
            f"Latest Date : "
            f"{latest_date:%d/%m/%Y}\n"
        )

        msg += (
            f"Records     : "
            f"{records} / {expected}\n\n"
        )

    return msg

# ==================================================
# RUN
# ==================================================

if __name__ == "__main__":

    main()
