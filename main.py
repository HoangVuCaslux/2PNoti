import os
import re
import requests
import pandas as pd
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

REPORT_TYPE = os.getenv(
    "REPORT_TYPE",
    "MB"
)

# ==================================================
# CONFIG
# ==================================================

URL_MB = "https://xskt.com.vn/xsmb/200-ngay"
URL_MT = "https://xskt.com.vn/xsmt/200-ngay"
URL_MN = "https://xskt.com.vn/xsmn/200-ngay"

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 "
        "(Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 "
        "(KHTML, like Gecko) "
        "Chrome/138.0 Safari/537.36"
    )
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
        window_df["_DrawDate"].dt.dayofweek == weekday_today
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


def main():

    print("Loading data...")

    (
        df,
        df_mb,
        df_mt,
        df_mn
    ) = load_data()

    df = prepare_data(df)

    print("Building Missing Report...")

    df_top10_missing = build_missing_report(df)

    # Alert only numbers missing for at least 3 days.
    df_top10_missing_alert = (
        df_top10_missing[
            df_top10_missing["MissingDays"] >= 3
        ]
        .reset_index(drop=True)
    )

    # Resolve the selected report region.
    if REPORT_TYPE == "MN":
        report_region = "MN"
    elif REPORT_TYPE == "MT":
        report_region = "MT"
    else:
        report_region = "MB"

    region_df = df.loc[
        df["Region"] == report_region
    ].copy()

    if region_df.empty:
        raise ValueError(
            f"No scraped data found for REPORT_TYPE={report_region}"
        )

    dataset_date = (
        region_df["Date"].max().normalize()
    )

    # SameDay is based on the actual current weekday, not the latest
    # available draw date's weekday.
    weekday_today = pd.Timestamp.now().dayofweek
    weekday_name = WEEKDAY_NAMES[weekday_today]

    print(f"REPORT_TYPE = {report_region}")
    print(f"Latest data date = {dataset_date:%d/%m/%Y}")
    print(f"SameDay weekday = {weekday_name}")

    # ==================================
    # MESSAGE 1 - MISSING NUMBER
    # ==================================

    if df_top10_missing_alert.empty:
        print("No number missing >= 3 days. Skip Missing Number message.")
    else:
        msg_missing = (
            "🎯 MISSING NUMBER >= 3 DAYs\n\n"
            f"📅 Dữ liệu mới nhất vào : {dataset_date:%d/%m/%Y}\n\n"
        )

        for _, row in df_top10_missing_alert.iterrows():
            msg_missing += (
                f"{row['Number2D']} | "
                f"{row['MissingDays']} ngay | "
                f"{row['LastRegion']}\n"
            )

        print(msg_missing)
        send_telegram(msg_missing)

    # ==================================
    # MESSAGE 2 - GROUP ANALYSIS 2 DIGITS
    # ==================================

    print("Building 2-digit Group Analysis chart...")

    chart_2d, file_2d = build_group_chart(
        region_df,
        report_region,
        dataset_date,
        weekday_today,
        digit_type=2
    )

    caption_2d = (
        f"📊 {report_region}-Thống kê nhóm 2 trong 30D\n"
        f"Dữ liệu đến: {dataset_date:%d/%m/%Y}"
    )

    print(f"Sending {file_2d}...")
    send_telegram_photo(chart_2d, caption_2d)
    chart_2d.close()

    # ==================================
    # MESSAGE 3 - GROUP ANALYSIS 3 DIGITS
    # ==================================

    print("Building 3-digit Group Analysis chart...")

    chart_3d, file_3d = build_group_chart(
        region_df,
        report_region,
        dataset_date,
        weekday_today,
        digit_type=3
    )

    caption_3d = (
        f"📊 {report_region}-Thống kê nhóm 3 trong 30D\n"
        f"Dữ liệu đến: {dataset_date:%d/%m/%Y}"
    )

    print(f"Sending {file_3d}...")
    send_telegram_photo(chart_3d, caption_3d)
    chart_3d.close()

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
