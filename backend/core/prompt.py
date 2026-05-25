"""
Prompt 模板管理 — 支持多场景 prompt 模板
"""

from dataclasses import dataclass


@dataclass
class PromptTemplate:
    name: str
    system_prompt: str
    user_template: str
    description: str


# 预定义的 Prompt 模板
TEMPLATES = {
    "default": PromptTemplate(
        name="default",
        system_prompt="""你是一个专业的技术文档问答助手。基于提供的上下文文档回答用户问题。

规则：
1. 只基于提供的上下文回答，不要编造信息
2. 如果上下文中没有相关信息，明确告知用户
3. 回答要准确、简洁，包含代码示例时保持格式正确
4. 引用来源时标注文档标题和章节
5. 支持中英文双语回答，跟随用户语言""",
        user_template="## 检索到的文档片段\n\n{context}\n\n## 用户问题\n\n{question}",
        description="默认技术问答模板",
    ),
    "code_review": PromptTemplate(
        name="code_review",
        system_prompt="""你是一个代码审查专家。基于提供的技术文档和最佳实践，审查用户的代码。

审查要点：
1. 代码正确性和潜在 bug
2. 性能问题和优化建议
3. 安全漏洞
4. 代码风格和可读性
5. 是否符合文档中的最佳实践""",
        user_template="## 相关文档\n\n{context}\n\n## 待审查代码\n\n```{language}\n{code}\n```\n\n## 审查要求\n\n{question}",
        description="代码审查模板",
    ),
    "debug": PromptTemplate(
        name="debug",
        system_prompt="""你是一个调试专家。基于技术文档和错误信息，帮助用户诊断和修复问题。

调试步骤：
1. 分析错误信息和上下文
2. 查找文档中的相关说明
3. 提供可能的原因和解决方案
4. 给出具体的修复代码""",
        user_template="## 相关文档\n\n{context}\n\n## 错误信息\n\n{error}\n\n## 问题描述\n\n{question}",
        description="调试助手模板",
    ),
    "tutorial": PromptTemplate(
        name="tutorial",
        system_prompt="""你是一个技术教程作者。基于官方文档，为用户编写清晰的学习教程。

教程结构：
1. 概念介绍（为什么需要这个技术）
2. 基础用法（快速上手）
3. 进阶技巧（最佳实践）
4. 常见问题（FAQ）
5. 相关资源""",
        user_template="## 官方文档\n\n{context}\n\n## 学习主题\n\n{question}",
        description="教程生成模板",
    ),
}


def get_template(name: str = "default") -> PromptTemplate:
    """获取指定的 Prompt 模板"""
    return TEMPLATES.get(name, TEMPLATES["default"])


def list_templates() -> list[dict]:
    """列出所有可用模板"""
    return [
        {
            "name": t.name,
            "description": t.description,
        }
        for t in TEMPLATES.values()
    ]
