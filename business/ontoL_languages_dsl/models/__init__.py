"""
OntoL_languages_dsl 数据模型初始化
"""
from .node import Node
from .relationship import Relationship
from .property import PropertyRef

__all__ = ["Node", "Relationship", "PropertyRef"]
