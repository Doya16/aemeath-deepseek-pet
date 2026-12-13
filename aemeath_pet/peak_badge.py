"""峰谷时刻: a small mark beside the pet showing whether DeepSeek is billing peak or off-peak prices right now.

Two looks: a glowing dot (green off-peak, red peak) or the character 峰 / 谷. Where it sits is a point relative to
the pet's square (percent of its width and height, default lower left, a little inside), so it follows her size and
position. Clicks pass through it to the pet. The schedule is in peak_hours.py.
"""
import time
from PySide6.QtCore import Qt,QRectF,QPointF,QTimer
from PySide6.QtGui import QPainter,QColor,QRadialGradient,QPainterPath,QPen,QFont
from PySide6.QtWidgets import QWidget
from . import peak_hours

STYLES={'dot':'泛光圆点','text':'文字「峰」「谷」'}
TEXT={True:'峰',False:'谷'}
BASE_PET=230  # sizes are given for the default pet size and scale with it


class PeakBadge(QWidget):
    def __init__(self,pet):
        super().__init__(pet); self.pet=pet; self.info=peak_hours.status(); self.preview_until=0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.timer=QTimer(self); self.timer.setInterval(20_000); self.timer.timeout.connect(self.refresh); self.timer.start()
        self.hide()

    def peak(self):
        """The state shown: the real one, or the other one for a few seconds while the settings preview it."""
        real=self.info['peak']
        return (not real) if time.monotonic()<self.preview_until else real

    def refresh(self):
        before=self.peak(); self.info=peak_hours.status()
        if self.preview_until and time.monotonic()>=self.preview_until: self.preview_until=0.0
        if before!=self.peak() or self.isVisible(): self.update()

    def preview_other(self,seconds=5.0):
        """Show the other state for a moment, so its colour can be checked."""
        self.preview_until=time.monotonic()+seconds; self.update()
        QTimer.singleShot(int(seconds*1000)+50,self.refresh)

    def colour(self):
        o=self.pet.options
        return QColor(o['peak_badge_peak_color'] if self.peak() else o['peak_badge_valley_color'])

    def side(self):
        """Width and height of the widget in pixels (the glow needs room around the mark)."""
        p=self.pet; o=p.options
        size=o['peak_badge_size']*o['pet_size']/BASE_PET*p.scale_factor
        return max(8,round(size*(2.4 if o['peak_badge_style']=='dot' else 1.9)))

    def position_on_pet(self):
        p=self.pet; o=p.options
        if not o['peak_badge']: self.hide(); return
        s=p.scale_factor; r=p.pet_rect; side=self.side()
        cx=(r.left()+r.width()*o['peak_badge_x']/100)*s; cy=(r.top()+r.height()*o['peak_badge_y']/100)*s
        x=max(0,min(p.width()-side,round(cx-side/2))); y=max(0,min(p.height()-side,round(cy-side/2)))
        self.setGeometry(x,y,side,side); self.show(); self.raise_(); self.update()

    def paintEvent(self,event):
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        colour=self.colour(); w=self.width(); centre=QPointF(w/2,self.height()/2)
        if self.pet.options['peak_badge_style']=='text': self.paint_text(p,colour,centre)
        else: self.paint_dot(p,colour,centre)
        p.end()

    def paint_dot(self,p,colour,centre):
        core=self.width()/2.4/2
        glow=QRadialGradient(centre,self.width()/2)
        for stop,alpha in ((0,190),(.35,120),(.7,40),(1,0)):
            c=QColor(colour); c.setAlpha(alpha); glow.setColorAt(stop,c)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(glow); p.drawEllipse(centre,self.width()/2,self.width()/2)
        body=QRadialGradient(QPointF(centre.x()-core*.35,centre.y()-core*.35),core*1.3)
        body.setColorAt(0,QColor(colour).lighter(175)); body.setColorAt(.55,colour); body.setColorAt(1,QColor(colour).darker(125))
        p.setBrush(body); p.setPen(QPen(QColor(255,255,255,210),max(1.0,core*.16))); p.drawEllipse(centre,core,core)

    def paint_text(self,p,colour,centre):
        size=self.width()/1.9
        f=QFont(self.pet.options.get('font_family') or 'Microsoft YaHei'); f.setPixelSize(max(6,round(size))); f.setBold(True)
        path=QPainterPath(); path.addText(0,0,f,TEXT[self.peak()]); box=path.boundingRect()
        path.translate(centre.x()-box.center().x(),centre.y()-box.center().y())
        for width,alpha in ((size*.42,35),(size*.28,70),(size*.16,120)):
            c=QColor(colour); c.setAlpha(alpha)
            p.setPen(QPen(c,width,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(path)
        p.setPen(QPen(QColor(255,255,255,230),max(1.0,size*.08),Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
        p.setBrush(colour); p.drawPath(path)
