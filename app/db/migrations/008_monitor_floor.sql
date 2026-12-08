-- 蹲岗一轮的「新增水位」。
-- 判断「这一轮新增了哪些岗位」不能按时间窗口（同一秒内入库的岗位时间戳一样，
-- 而且历史任务补采会污染），改成投递前记下 job 表当前最大 id，跑完取 id 更大的。
-- 水位属于「这一轮」而不是「这个任务」，所以放在 monitor_run 上。

ALTER TABLE monitor_run ADD COLUMN job_floor INTEGER DEFAULT 0;