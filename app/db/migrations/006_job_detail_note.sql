-- 详情补全的失败痕迹。
-- 猎聘/51job 上不少岗位窗口是「该职位已暂停招聘」，详情页结构还在但 JD 是空的。
-- 这类岗位不该被反复重试（每次都要开一个页面，等于白挨风控），也不能把
-- detail_fetched_at 写上去冒充「已补全」，所以单独留一列记原因。
ALTER TABLE job ADD COLUMN detail_note TEXT;