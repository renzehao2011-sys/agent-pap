"""PAP 核心包。

2026-12-06 整理：26 个原本散在仓库根目录的模块收进这个包。
分层关系见 docs/DEPENDENCY.md（由 tools/gen_deps.py 生成），
物理目录不表达层级——依赖是图，不是树。

导入方式：
    from pap import store
    from pap.build_system import build_system
"""
