"""
feature_tools.py
----------------
Tools for the Feature Agent. Data comes from PostgreSQL.
"""
from database import repository as repo
from tools.tool_base import BaseTool, ToolResult


class FeatureTools(BaseTool):

    def get_feature_matrix(self) -> ToolResult:
        return self._call("get_feature_matrix", repo.get_feature_matrix)

    def get_feature_documentation(self, feature_name: str) -> ToolResult:
        def _inner():
            return repo.get_feature_doc(feature_name) or {
                "name": feature_name, "description": "No documentation found.",
                "setup": "Contact support."}
        return self._call("get_feature_documentation", _inner)

    def list_documentation(self) -> ToolResult:
        return self._call("list_documentation", repo.list_feature_docs)

    def validate_configuration(self, feature: str, plan: str) -> ToolResult:
        def _inner():
            available = bool(repo.get_feature_matrix().get(plan, {}).get(feature, False))
            return {"feature": feature, "plan": plan, "available": available,
                    "message": f"'{feature}' is {'available' if available else 'NOT available'} "
                               f"on the {plan} plan."}
        return self._call("validate_configuration", _inner)

    def check_feature_limits(self, feature: str, plan: str) -> ToolResult:
        def _inner():
            features = repo.get_feature_matrix().get(plan, {})
            return {"feature": feature, "plan": plan,
                    "limits": {k: v for k, v in features.items() if "limit" in k}}
        return self._call("check_feature_limits", _inner)
