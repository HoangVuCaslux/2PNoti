import os
import re
import requests
import pandas as pd
import numpy as np
import io
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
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
