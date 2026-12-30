# 隐蔽传输速率（re / re）
来源：A(5)；D 表1
隐蔽性，隐蔽模式段，单位 bit/s，越大越好。
输入 records.hidden，字段 start_s, end_s, payload_bits。
计算式为 payload_bits / Te。
同一隐蔽报文正确接收的净荷比特数除以该事务传输时延。排除重传重复比特和协议开销。Te 必须大于零。
