# 重构时间（Tcon / Tcon）
来源：A(5)；D 表1
自愈性，退出重构段，单位 s，越小越好。
输入 records.route，字段 start_s, nodes, active_s。
计算式为 max(active_s) - start_s。
从重构启动 TC1 到新路由全部节点配置生效。TC2 取最晚的节点生效时刻，不取首个成功包时刻。缺节点须复核。
