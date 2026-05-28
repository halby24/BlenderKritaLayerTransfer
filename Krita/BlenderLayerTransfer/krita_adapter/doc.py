from dataclasses import dataclass
from krita import Krita


@dataclass
class DocumentColorInfo:
    width: int
    height: int
    color_depth: str
    color_model: str
    color_profile: str


class Doc:
    @staticmethod
    def doc():
        return Krita.instance().activeDocument()

    @staticmethod
    def getColorInfo():
        doc = Doc.doc()
        return DocumentColorInfo(
            width=doc.width(),
            height=doc.height(),
            color_depth=doc.colorDepth(),
            color_model=doc.colorModel(),
            color_profile=doc.colorProfile(),
        )
