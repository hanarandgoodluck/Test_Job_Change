"""猎聘的页面常量。

平台改版时**只改这个文件**，不要动 liepin.py。
2026-12 实测（见 data/logs/probe-liepin.html）。
"""

BASE = "https://www.liepin.com"
SEARCH_URL = "https://www.liepin.com/zhaopin/"
LOGIN_URL = "https://www.liepin.com/user/login/"

# 列表卡片
# 2026 实测：卡片类名带构建哈希前缀（_40108xxx），稳定的只有语义类名
# jobCardPcContainer / jobTitleBox / jobDetailBox / jobCompanyInfoBox / companyName。
CARD_SELECTORS = [
    ".jobCardPcContainer",
    "div[data-tlg-elem-id='c_pc_search_job_listcard']",
    ".job-list-box li",
]

TITLE = [".jobTitleBox > div:first-child", ".jobTitleBox .ellipsis-1", ".job-name"]
# 薪资 span 只有哈希类名，没有稳定选择器 → 由 liepin.py 用 innerText 正则兜
SALARY = []
COMPANY = [".companyName", ".jobCompanyInfoBox .companyName"]
AREA = [".jobTitleBox > div:nth-child(2)", ".job-dq-box"]
TAGS = [".jobDetailBox > div:nth-child(2) span", ".job-labels-box span"]
LINK = ["a[data-nick='job-detail-job-info']", "a[href*='/job/']", "a"]
PUBLISH = []

# 判断登录
AUTH_COOKIES = ("c_flag", "liepin_login", "need_bind", "access_token", "uuid")
LOGGED_IN_SELECTORS = [".user-info", ".header-user", ".user-name", "a[href*='/user/profile/']"]

VERIFY_URL_KEYWORDS = ("verify", "captcha", "safe", "antispam", "security")
VERIFY_SELECTORS = [".geetest_panel", "#captcha", ".verify-box", ".risk-wrapper"]
BLOCK_TEXT_KEYWORDS = ("访问过于频繁", "请输入验证码", "人机验证", "安全验证", "访问受限")

# ---------------- 详情页 ----------------
# 详情页：https://www.liepin.com/job/{id}.shtml
DETAIL_JD_SELECTORS = [
    ".job-intro-container .paragraph",
    ".job-intro-container",
    ".job-description",
]
DETAIL_WELFARE_SELECTOR = ".job-welfare .labels-tag, .comp-tags span"
DETAIL_SKILL_SELECTOR = ".job-qualifications span, .job-labels-box .labels-tag"
DETAIL_COMPANY_NAME_SELECTORS = [".company-info .company-name", ".company-name", ".title-info h1"]
DETAIL_ADDRESS_SELECTORS = [".job-address", ".location-address", ".job-intro-container .address"]

# 猎聘的城市码（dqs 参数）。这些是从搜索页的城市下拉框里直接读出来的
# （data-key="dq" data-code / data-name），别再凭印象填：
# 第一版把 060020 当成重庆，结果打开的是南京 —— 猎聘的一级市码不是两位。
CITY_CODES = {
    "全国": "410",
    "北京": "010",
    "上海": "020",
    "天津": "030",
    "重庆": "040",
    "广州": "050020",
    "深圳": "050090",
    "南京": "060020",
    "苏州": "060080",
    "杭州": "070020",
    "武汉": "170020",
    "大连": "210040",
    "西安": "270020",
    "成都": "280020",
}