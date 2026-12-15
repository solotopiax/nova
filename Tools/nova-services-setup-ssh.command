#!/bin/sh
# 双击只设置公钥登录，授权确认和验证由远程更新入口统一处理。
exec "$(dirname "$0")/nova-services-remote.command" --setup-ssh
