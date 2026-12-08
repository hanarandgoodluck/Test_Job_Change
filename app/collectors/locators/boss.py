"""Boss 直聘的页面常量。

平台改版时**只改这个文件**，不要动 boss.py。
每条选择器给多个候选，解析时按顺序试，命中即用。
"""

BASE = "https://www.zhipin.com"
LOGIN_URL = f"{BASE}/web/user/?ka=header-login"
SEARCH_URL = f"{BASE}/web/geek/job"

# 列表卡片（从外到内）
CARD_SELECTORS = ["li.job-card-wrapper", "div.job-card-wrapper", "li.job-card-box"]

TITLE = [".job-name", ".job-title .job-name", "a .job-name"]
SALARY = [".salary", ".job-salary", ".red"]
COMPANY = [".company-name", ".boss-name", ".company-info .company-name"]
AREA = [".job-area", ".job-area-wrapper .job-area", ".company-location"]
TAGS = [".tag-list li", ".job-tags span", ".tag-list span"]
LINK = ["a.job-card-left", "a.job-card-wrapper", "a"]

# 判断登录：cookie 名 + 页面元素，任一命中即视为已登录
AUTH_COOKIES = ("bst", "geek_zp_token", "zp_token")
LOGGED_IN_SELECTORS = [".user-nav", ".header-user", "a[ka='header-logout']", ".nav-figure"]

# 安全验证特征
VERIFY_URL_KEYWORDS = ("verify", "safe", "captcha")
VERIFY_SELECTORS = [".verify-slider", "#captcha", ".geetest_panel", ".bili-captcha"]

# ---------------- 详情页 ----------------
# 职位描述：JD 区块和「公司介绍」区块共用 .job-sec-text，靠父级 class 区分，
# 所以这里用 :not(.job-detail-company) 把公司介绍排除掉。
DETAIL_JD_SELECTORS = [
    ".job-detail-section:not(.job-detail-company) .job-sec-text",
    ".job-detail-section .job-sec-text",
]
DETAIL_INTRO_SELECTORS = [".job-detail-company .job-sec-text", ".company-info-box .job-sec-text"]
# 福利标签：页面上同一个 .job-tags 会出现两次（折叠层 + 展开层），解析时去重
DETAIL_WELFARE_SELECTOR = ".job-tags span"
# 技能关键词（详情页比列表卡片更全）
DETAIL_SKILL_SELECTOR = ".job-keyword-list li"
# 公司名在侧栏的 logo 链接 title 上
DETAIL_COMPANY_NAME_SELECTORS = [".sider-company .company-info a[title]", ".company-info a[title]"]
# 侧栏公司信息：融资阶段 / 规模 / 行业 是 .company-info 的**兄弟** p，
# 不是它的子节点（踩过一次：写成 .company-info p 会一条都抓不到）
DETAIL_COMPANY_META_SELECTOR = ".sider-company > p, .sider-company .company-info p"
DETAIL_ADDRESS_SELECTORS = [".location-address", ".job-location .location-address"]
# 详情页侧栏里指向公司主页的链接，用来给公司补全找入口
DETAIL_COMPANY_LINK_SELECTOR = 'a[href*="/gongsi/"]'
# 页头导航里也有个 href="/gongsi/" 的「公司」链接，直接 querySelector 会抓到它，
# 所以必须先限定在侧栏范围里，再校验 href 确实是 /gongsi/{id}.html
DETAIL_COMPANY_LINK_SCOPES = [".sider-company", ".job-detail-company", ".company-info", "body"]

# ---------------- 公司主页 ----------------
GONGSI_URL_TPL = BASE + "/gongsi/{company_id}.html"
GONGSI_NAME_SELECTORS = ["h1.name", ".info .name", "h1"]
# 「未融资·100-499人·计算机软件」三段挤在一个 p 里，用 em 分隔
GONGSI_INFO_SELECTOR = ".info p"
GONGSI_INTRO_SELECTOR = ".company-info-box .job-sec .text"
GONGSI_STAT_SELECTOR = ".company-stat span"
GONGSI_BUSINESS_SELECTOR = ".company-business .business-detail li"
GONGSI_ADDRESS_SELECTORS = [".location-address", ".job-location .location-address"]

CITY_CODES = {
    "全国": "100010000",
    "北京": "101010100",
    "上海": "101020100",
    "广州": "101280100",
    "深圳": "101280600",
    "杭州": "101210100",
    "成都": "101270100",
    "重庆": "101040100",
    "武汉": "101200100",
    "南京": "101190100",
    "西安": "101110100",
    "苏州": "101190400",
    "长沙": "101250100",
    "郑州": "101180100",
}