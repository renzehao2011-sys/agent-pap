"""PAP 核心包。

2026-12-06 整理：26 个原本散在仓库根目录的模块收进这个包。
分层关系见 docs/DEPENDENCY.md（由 tools/gen_deps.py 生成），
物理目录不表达层级——依赖是图，不是树。

导入方式：
    from pap import store
    from pap.build_system import build_system
"""

# 版本号唯一来源。
#
# 为什么要有这个常量：Heavy 线的产物（config/params.json、训练好的模型）
# 必须声明「适配哪个 Light 版本」，Light 读到不匹配的要告警。
# 没有代码级版本号时，这个检查只能靠 CHANGELOG 猜——两处维护必然漂移。
#
# tests/test_version_sync.py 保证本常量与 CHANGELOG 最新版本一致。
__version__ = "1.6.1"
