"""前程无忧 51job 的页面常量。

平台改版时**只改这个文件**，不要动 job51.py。
2026-12 实测（见 data/logs/probe-job51.html）。
"""

BASE = "https://www.51job.com"
SEARCH_URL = "https://we.51job.com/pc/search"
LOGIN_URL = "https://login.51job.com/login.php"

# 列表卡片
CARD_SELECTORS = [
    ".joblist-item",
    "div.joblist-item",
    ".joblist .joblist-item",
]

TITLE = [".joblist-item-job .job-title", ".joblist-item-job-name", ".job-title", "a[href*='jobs.51job.com']"]
SALARY = [".joblist-item-job .job-salary", ".job-salary", ".sal"]
COMPANY = [".joblist-item-company .job-company", ".job-company", ".cname"]
AREA = [".joblist-item-job .job-area", ".job-area", ".area"]
TAGS = [".joblist-item-tags .tag", ".tags .tag", ".job-tags span"]
LINK = ["a.joblist-item-job", "a[href*='jobs.51job.com']", "a"]
PUBLISH = [".joblist-item-job .job-time", ".job-time"]

# 判断登录：51job 的核心 cookie 是 jobarea / 51job 登录态
AUTH_COOKIES = ("51job", "guid", "slave_site", "islogin", "user_track")
LOGGED_IN_SELECTORS = [".user-info", ".header-user", ".uname", "a[href*='resume']"]

VERIFY_URL_KEYWORDS = ("verify", "captcha", "safe", "antispam", "punish")
VERIFY_SELECTORS = [".geetest_panel", "#captcha", ".verifybox", ".antibot"]
BLOCK_TEXT_KEYWORDS = ("访问过于频繁", "请输入验证码", "人机验证", "安全验证", "访问异常")

# ---------------- 详情页 ----------------
# 51job 的详情页仍是老站结构：https://jobs.51job.com/{city}/{id}.html
DETAIL_JD_SELECTORS = [".job_msg", ".bmsg.job_msg", "div.job_msg"]
DETAIL_WELFARE_SELECTOR = ".jtag .sp4, .job_msg .sp4"
DETAIL_SKILL_SELECTOR = ".job_msg .sp4"
DETAIL_COMPANY_NAME_SELECTORS = [".cname a[title]", ".cname", ".company-name"]
DETAIL_ADDRESS_SELECTORS = [".bmsg.inbox .job_address", ".job_address", ".location-address"]

CITY_CODES = {
    "全国": "000000",
    "北京": "010000",
    "上海": "020000",
    "广州": "030200",
    "深圳": "040000",
    "重庆": "060000",
    "杭州": "080200",
    "成都": "090200",
    "武汉": "180200",
    "南京": "070200",
    "西安": "200200",
    "苏州": "070300",
    "长沙": "190200",
    "郑州": "170200",
}