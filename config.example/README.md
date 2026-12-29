# config.example

本目录是 `config/` 的模板。实际使用时把需要的文件复制到仓库根目录的 `config/`，
填入你自己的值。`config/` 已被 `.gitignore` 排除，不会进入版本库。

| 模板 | 实际文件 | 用途 |
| --- | --- | --- |
| `monitor.key.example` | `config/monitor.key` | 上位机与板端的监控配对凭据 |
| `daily.key.example` | `config/daily.key` | 日常助手数据同步密钥（双端相同） |
| `bluetooth.txt.example` | `config/bluetooth.txt` | Windows 传出蓝牙 COM 端口 |
| `board-host.txt.example` | `config/board-host.txt` | 板端 IP 或主机名 |
| `board-user.txt.example` | `config/board-user.txt` | 板端桌面用户名 |

另外 `desktop/authorize_mall.py` 需要 `config/board_hosts`（known_hosts 格式的板端 SSH 主机指纹），
请从板端 `/etc/ssh/ssh_host_ed25519_key.pub` 核验后写入。
