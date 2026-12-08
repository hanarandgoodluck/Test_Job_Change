"""智联招聘的页面常量。

平台改版时**只改这个文件**，不要动 zhaopin.py。
每条选择器给多个候选，解析时按顺序试，命中即用。

2026-12 实测（见 data/logs/probe-zhaopin.html）：
  搜索结果页是 SPA，卡片容器 `.joblist-box__item`，标题在
  `.iteminfo__line1__jobname`（a 标签，title 属性是完整标题），
  薪资 `.iteminfo__line1__salary`，公司 `.iteminfo__line1__compname__texts__text`。
"""

BASE = "https://www.zhaopin.com"
SEARCH_URL = "https://sou.zhaopin.com/"
LOGIN_URL = "https://sou.zhaopin.com/?kw=&jl=489"

# 列表卡片（从外到内）
CARD_SELECTORS = [
    ".joblist-box__item",
    ".joblist-box__item__wrap",
    "div.joblist-box__item.clearfix",
]

TITLE = [".iteminfo__line1__jobname", ".iteminfo__line1__jobname a", "a.iteminfo__line1__jobname"]
SALARY = [".iteminfo__line1__salary", ".iteminfo__line1__salary__text"]
COMPANY = [
    ".iteminfo__line1__compname__texts__text",
    ".iteminfo__line1__compname",
    ".company-name",
]
AREA = [".iteminfo__line2__jobdesc__demand__item", ".iteminfo__line3__otherinfo__text"]
TAGS = [".iteminfo__line2__jobdesc__demand span", ".joblist-box__tag span", ".iteminfo__line2__jobdesc__demand__item"]
LINK = ["a.iteminfo__line1__jobname", "a[href*='jobs.zhaopin.com']", "a"]

# 发布时间在卡片右下角，形如「今天发布」
PUBLISH = [".iteminfo__line3__otherinfo__time", ".iteminfo__line3__otherinfo"]

# 判断登录：cookie 名 + 页面元素，任一命中即视为已登录
AUTH_COOKIES = ("zhaopin_login", "at", "token", "c_flag", "zp_client_id")
LOGGED_IN_SELECTORS = [".user-info", ".header-user", ".zp-user", "a[href*='/c/resume/']"]

# 安全验证特征
VERIFY_URL_KEYWORDS = ("verify", "captcha", "safe", "antispam")
VERIFY_SELECTORS = [".zppage-error", "#captcha", ".geetest_panel", ".risk-modal", ".verify-box"]
# 智联的风控有时不是滑块，而是一整页「访问过于频繁」提示
BLOCK_TEXT_KEYWORDS = ("访问过于频繁", "请输入验证码", "人机验证", "安全验证")

# ---------------- 详情页 ----------------
# 详情页：https://jobs.zhaopin.com/{jobNumber}.htm
DETAIL_JD_SELECTORS = [
    ".describtion__detail-content",
    ".describtion__detail",
    "div.describtion",
]
DETAIL_WELFARE_SELECTOR = ".welfare__item, .highlights__item"
DETAIL_SKILL_SELECTOR = ".describtion__detail-content .skill, .skill__item"
DETAIL_COMPANY_NAME_SELECTORS = [".company__title", ".company-title", ".company-name"]
DETAIL_ADDRESS_SELECTORS = [".location-address", ".job-address", ".describtion__detail-content .address"]

CITY_CODES = {
    "全国": "489",
    "北京": "530",
    "上海": "538",
    "广州": "763",
    "深圳": "765",
    "杭州": "653",
    "成都": "801",
    "重庆": "551",
    "武汉": "736",
    "南京": "635",
    "西安": "854",
    "苏州": "639",
    "长沙": "749",
    "郑州": "719",
}