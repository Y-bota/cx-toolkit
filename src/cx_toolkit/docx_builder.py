"""生成带内嵌图片的 docx（纯标准库）。

输入 Markdown 约定：
  ![img](/abs/path.png)  行内图片，单独成段
  # / ## / ### 标题、- 选项、> 引用
"""
import re, zipfile, html, os, sys
from xml.sax.saxutils import escape

EMU_PER_PX = 9525  # 96 DPI


class DocxBuilder:
    def __init__(self, max_width_emu=5486400):
        self.body = []
        self.images = []      # [(rId, filename, abs_path, cx, cy)]
        self.rels = []
        self.max_w = max_width_emu
        self.max_h = 7500000
        self._rid = 0

    # ---------- 图片 ----------
    def add_image(self, path, width_px=None):
        if not os.path.exists(path):
            self.body.append(self._p("[图片缺失: %s]" % os.path.basename(path)))
            return
        try:
            w, h = image_size(path)
        except Exception:
            w, h = 800, 600
        # 按“目标显示宽度”缩放，而非按原图像素 1:1（否则高 DPI 截图会缩得极小）
        target = self.max_w
        if width_px:
            target = min(target, int(width_px * EMU_PER_PX))
        if w <= 0 or h <= 0:
            w, h = 800, 600
        ratio = h / w
        cx = target
        cy = int(cx * ratio)
        # 过高的长截图按高度上限再收一次
        if cy > self.max_h:
            cy = self.max_h
            cx = int(cy / ratio)
        self._rid += 1
        rid = f"rId{self._rid}"
        ext = os.path.splitext(path)[1].lower()
        ct = "png" if ext == ".png" else ("jpeg" if ext in (".jpg", ".jpeg") else "png")
        fname = f"image{self._rid}.{ct}"
        self.images.append((rid, fname, path, cx, cy, ct))
        drawing = (
            '<w:p><w:pPr><w:jc w:val="left"/></w:pPr><w:r><w:drawing>'
            f'<wp:inline distT="0" distB="0" distL="0" distR="0" '
            'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">'
            f'<wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{self._rid}" name="Picture {self._rid}"/>'
            '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            f'<pic:nvPicPr><pic:cNvPr id="{self._rid}" name="{fname}"/><pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{rid}" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"/>'
            '<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
            '</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'
        )
        self.body.append(drawing)
        self.rels.append(
            f'<Relationship Id="{rid}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
            f'Target="media/{fname}"/>')

    # ---------- 段落 ----------
    def _p(self, text, bold=False, size=None, align=None, indent=None, color=None):
        pr = []
        if align: pr.append(f'<w:jc w:val="{align}"/>')
        if indent: pr.append(f'<w:ind w:left="{indent}"/>')
        rpr = []
        if bold: rpr.append("<w:b/>")
        if size: rpr.append(f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>')
        if color: rpr.append(f'<w:color w:val="{color}"/>')
        rpr_s = f'<w:rPr>{"".join(rpr)}</w:rPr>' if rpr else ""
        ppr = f'<w:pPr>{rpr_s}{"".join(pr)}</w:pPr>' if (pr or rpr) else ""
        return f'<w:p>{ppr}<w:r>{rpr_s}<w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'

    def h1(self, t): self.body.append(self._p(t, bold=True, size=36, align="center"))
    def h2(self, t): self.body.append(self._p(t, bold=True, size=30))
    def h3(self, t): self.body.append(self._p(t, bold=True, size=24))
    def p(self, t):  self.body.append(self._p(t))
    def opt(self, t): self.body.append(self._p(t, indent=420))
    def note(self, t): self.body.append(self._p(t, indent=420, color="C00000"))

    def _rels_xml(self):
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                + "".join(self.rels) + "</Relationships>")

    def save(self, path):
        document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body>' + "".join(self.body) +
            '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" '
            'w:header="720" w:footer="720" w:gutter="0"/></w:sectPr></w:body></w:document>')

        types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Default Extension="png" ContentType="image/png"/>'
            '<Default Extension="jpeg" ContentType="image/jpeg"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            '</Types>')

        root_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>')

        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", types)
            z.writestr("_rels/.rels", root_rels)
            z.writestr("word/document.xml", document)
            z.writestr("word/_rels/document.xml.rels", self._rels_xml())
            for rid, fname, p, cx, cy, ct in self.images:
                z.write(p, f"word/media/{fname}")
        return path


def image_size(path):
    """读取 PNG/JPEG/GIF 宽高（不依赖 PIL）。"""
    with open(path, "rb") as f:
        head = f.read(32)
        if head.startswith(b"\x89PNG"):
            f.seek(16); w, h = int.from_bytes(f.read(4), "big"), int.from_bytes(f.read(4), "big")
            return w, h
        if head.startswith(b"\xff\xd8"):
            f.seek(2)
            while True:
                b = f.read(1)
                while b and b != b"\xff": b = f.read(1)
                while b == b"\xff": b = f.read(1)
                if not b: break
                marker = b[0]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3):
                    f.read(3)
                    h = int.from_bytes(f.read(2), "big"); w = int.from_bytes(f.read(2), "big")
                    return w, h
                seg = int.from_bytes(f.read(2), "big")
                f.seek(seg - 2, 1)
        if head.startswith(b"GIF8"):
            return int.from_bytes(head[6:8], "little"), int.from_bytes(head[8:10], "little")
    raise ValueError("unknown image")
