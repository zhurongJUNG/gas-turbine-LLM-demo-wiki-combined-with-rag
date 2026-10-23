# -*- coding: utf-8 -*-
"""为 output.pptx 的 4 张内容页生成结构图(纯 PPT 形状,无外部图)。
输出覆盖 unpacked/ppt/slides/ 下 slide13/16/17/19.xml。
坐标单位 EMU;幻灯片 12192000 x 6858000 (16:9)。"""
import os

OUT = r"d:\AI dev\gas-turbine-LLM-demo-wiki-combined-with-rag\unpacked\ppt\slides"

# 主题配色
BLUE="4874CB"; ORANGE="EE822F"; TEAL="30C0B4"; GOLD="F2BA02"; GREEN="75BD42"
RED="E54C5E"; NAVY="44546A"; LIGHT="E7E6E6"; WHITE="FFFFFF"; DARK="262626"; GRAY="9CA3AF"; LBLUE="D6E0F0"

def esc(s): return s.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")

def rect(i, x,y,cx,cy, fill, lines, tcolor=WHITE, sz=1500, bold=True, line=None, algn="ctr"):
    """lines: list[str] 每项一段。"""
    paras=""
    for ln in lines:
        paras+=f'<a:p><a:pPr algn="{algn}"/><a:r><a:rPr lang="zh-CN" altLang="en-US" sz="{sz}" b="{"1" if bold else "0"}"><a:solidFill><a:srgbClr val="{tcolor}"/></a:solidFill></a:rPr><a:t>{esc(ln)}</a:t></a:r></a:p>'
    lnxml = f'<a:ln w="9525"><a:solidFill><a:srgbClr val="{line}"/></a:solidFill></a:ln>' if line else '<a:ln><a:noFill/></a:ln>'
    return f'''      <p:sp>
        <p:nvSpPr><p:cNvPr id="{i}" name=""/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>
        <p:spPr>
          <a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>
          <a:prstGeom prst="roundRect"><a:avLst><a:gd name="adj" fmla="val 6000"/></a:avLst></a:prstGeom>
          <a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>
          {lnxml}
        </p:spPr>
        <p:txBody>
          <a:bodyPr anchor="ctr" lIns="91440" tIns="45720" rIns="91440" bIns="45720" wrap="square"/>
          <a:lstStyle/>
          {paras}
        </p:txBody>
      </p:sp>
'''

def arrow(i, x,y,cx,cy, color, direction="down"):
    prst = "downArrow" if direction=="down" else "rightArrow"
    return f'''      <p:sp>
        <p:nvSpPr><p:cNvPr id="{i}" name=""/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>
        <p:spPr>
          <a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>
          <a:prstGeom prst="{prst}"><a:avLst/></a:prstGeom>
          <a:solidFill><a:srgbClr val="{color}"/></a:solidFill>
        </p:spPr>
        <p:txBody><a:bodyPr anchor="ctr" lIns="0" tIns="0" rIns="0" bIns="0"/><a:lstStyle/><a:p/></p:txBody>
      </p:sp>
'''

def hline(i, x,y,cx, color, w=22225):
    """水平连线,右端三角箭头。cy 固定 0(水平线)。"""
    return f'''      <p:cxnSp>
        <p:nvCxnSpPr><p:cNvPr id="{i}" name=""/><p:cNvCxnSpPr/><p:nvPr/></p:nvCxnSpPr>
        <p:spPr>
          <a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="0"/></a:xfrm>
          <a:prstGeom prst="line"><a:avLst/></a:prstGeom>
          <a:ln w="{w}"><a:solidFill><a:srgbClr val="{color}"/></a:solidFill><a:tailEnd type="triangle" w="med" len="med"/></a:ln>
        </p:spPr>
        <p:txBody/>
      </p:cxnSp>
'''

def oval(i, x,y,cx,cy, fill, lines, tcolor=WHITE, sz=1400):
    paras=""
    for ln in paras: pass
    ps=""
    for ln in lines:
        ps+=f'<a:p><a:pPr algn="ctr"/><a:r><a:rPr lang="zh-CN" altLang="en-US" sz="{sz}" b="1"><a:solidFill><a:srgbClr val="{tcolor}"/></a:solidFill></a:rPr><a:t>{esc(ln)}</a:t></a:r></a:p>'
    return f'''      <p:sp>
        <p:nvSpPr><p:cNvPr id="{i}" name=""/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>
        <p:spPr>
          <a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>
          <a:prstGeom prst="ellipse"><a:avLst/></a:prstGeom>
          <a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>
          <a:ln w="9525"><a:solidFill><a:srgbClr val="{WHITE}"/></a:solidFill></a:ln>
        </p:spPr>
        <p:txBody><a:bodyPr anchor="ctr" lIns="0" tIns="0" rIns="0" bIns="0"/><a:lstStyle/>{ps}</p:txBody>
      </p:sp>
'''

def slide(title, shapes):
    return f'''<?xml version="1.0" encoding="utf-8"?>
<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:cSld>
    <p:spTree>
      <p:nvGrpSpPr>
        <p:cNvPr id="1" name=""/>
        <p:cNvGrpSpPr/>
        <p:nvPr/>
      </p:nvGrpSpPr>
      <p:grpSpPr>
        <a:xfrm>
          <a:off x="0" y="0"/>
          <a:ext cx="0" cy="0"/>
          <a:chOff x="0" y="0"/>
          <a:chExt cx="0" cy="0"/>
        </a:xfrm>
      </p:grpSpPr>
      <p:sp>
        <p:nvSpPr>
          <p:cNvPr id="2" name="标题 1"/>
          <p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>
          <p:nvPr><p:ph type="title"/></p:nvPr>
        </p:nvSpPr>
        <p:spPr/>
        <p:txBody>
          <a:bodyPr/>
          <a:lstStyle/>
          <a:p><a:r><a:rPr lang="zh-CN" altLang="en-US" dirty="0"/><a:t>{esc(title)}</a:t></a:r><a:endParaRPr lang="zh-CN" altLang="en-US" dirty="0"/></a:p>
        </p:txBody>
      </p:sp>
{shapes}    </p:spTree>
  </p:cSld>
  <p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
</p:sld>
'''

# ============ 图1: 总体架构 (slide13) ============
def diagram_arch():
    s=""
    x,cx=800000,10592000
    cy=680000
    rows=[
        (1380000, BLUE,  WHITE, ["交互层  ·  运维操作仪表盘 + 对话式交互"], 1500),
        (2170000, ORANGE,WHITE, ["调度框架  ·  意图识别 / 智能路由 / 结果整合    ＋    触发引擎(一键·定时·条件)"], 1400),
        (2960000, TEAL,  WHITE, ["设备运维 Agent","运营优化 Agent"], 1700),
        (3750000, GOLD,  DARK,  ["能力层  ·  监测数据 · 预警诊断 · 能效/耗差/对标 · 逐级分解 · 根因推理 · 技术知识库"], 1350),
        (4540000, GREEN, WHITE, ["LLM 底座  ·  本地开源大模型 Qwen / ChatGLM + LangChain 框架(数据不出厂)"], 1450),
    ]
    i=3
    arrow_ys=[2070000,2860000,3650000,4440000]
    ai=0
    for (y,fill,tc,lines,sz) in rows:
        # multi-column row 3: two sub-boxes side by side
        if len(lines)==2 and y==2960000:
            s+=rect(i, 1500000,y,4000000,cy, TEAL,["设备运维 Agent"],WHITE,1600)
            i+=1
            s+=rect(i, 6692000,y,4000000,cy, TEAL,["运营优化 Agent"],WHITE,1600)
            i+=1
        else:
            s+=rect(i, x,y,cx,cy, fill,lines,tc,sz)
            i+=1
        if ai<len(arrow_ys):
            s+=arrow(i, 5896000,arrow_ys[ai],400000,90000, NAVY,"down"); i+=1; ai+=1
    return s

# ============ 图2: 能效监测 (slide16) ============
def diagram_eff():
    s=""
    i=3
    # 四大部件横向流程
    comps=[("压气机",BLUE),("燃烧室",ORANGE),("透平",TEAL),("发电机",GREEN)]
    bx=671000; bcx=2300000; gap=550000; by=1450000; bcy=1000000
    xs=[]
    for idx,(name,col) in enumerate(comps):
        x=bx+idx*(bcx+gap); xs.append(x)
        s+=rect(i, x,by,bcx,bcy, col,[name],WHITE,2200); i+=1
    # 部件间右箭头
    for idx in range(3):
        ax=xs[idx]+bcx
        s+=arrow(i, ax,1850000,gap,200000, NAVY,"right"); i+=1
    # 指标标题带
    s+=rect(i, 1500000,2700000,9192000,520000, GOLD,["七大能效指标  ·  实时计算  ·  与动态基准值偏差同步监测"],DARK,1500); i+=1
    # 7 指标芯片
    chips=["发电气耗","压气机效率","燃烧效率","透平效率","热耗率","发电效率","联合循环效率"]
    nch=7; ccx=1500000; cgap=40000; total=nch*ccx+(nch-1)*cgap
    chx=(12192000-total)//2
    for idx,c in enumerate(chips):
        x=chx+idx*(ccx+cgap)
        s+=rect(i, x,3400000,ccx,620000, LIGHT,[c],NAVY,1250,line=BLUE); i+=1
    # 底部带
    s+=rect(i, 800000,4250000,10592000,560000, BLUE,["动态基准值模型  ·  基准随工况自动调整,替代固定设计值  ·  超阈值高亮预警  ·  刷新 ≤ 1 分钟"],WHITE,1450); i+=1
    return s

# ============ 图3: 逐级分解与根因 (slide17) ============
def diagram_root():
    s=""
    i=3
    def down(y):
        nonlocal i
        s2=arrow(i,5896000,y,400000,90000,NAVY,"down"); i+=1; return s2
    # Row1
    s+=rect(i, 2500000,1380000,7192000,620000, BLUE,["总热耗率 / 效率偏差"],WHITE,1700); i+=1
    s+=down(2010000)
    # Row2 三子系统
    subs=[("压气机贡献度",ORANGE),("燃烧室贡献度",TEAL),("透平贡献度",GOLD)]
    sx=1500000; scx=3000000; sgap=96000
    for idx,(name,col) in enumerate(subs):
        tc = DARK if col==GOLD else WHITE
        s+=rect(i, sx+idx*(scx+sgap),2230000,scx,720000, col,[name],tc,1500); i+=1
    s+=down(2960000)
    # Row3 部件级
    s+=rect(i, 1500000,3180000,9192000,620000, NAVY,["部件级贡献度  ·  压气机叶片 / 燃烧器喷嘴 / 透平叶片 / 换热器"],WHITE,1400); i+=1
    s+=down(3810000)
    # Row4 根因引擎
    s+=rect(i, 2000000,4030000,8192000,720000, GREEN,["根因推理引擎  ·  专家规则库 + 因果图推理  ·  融合温度/压力/振动/历史多源证据"],WHITE,1450); i+=1
    s+=down(4760000)
    # Row5 结论
    s+=rect(i, 2000000,4980000,8192000,720000, RED,["Top-N 候选根因  ·  置信度排序 + 推理路径 + 证据链  →  LLM 自然语言诊断结论与维修建议"],WHITE,1400); i+=1
    return s

# ============ 图4: 阶段时间线 (slide19) ============
def diagram_road():
    s=""
    i=3
    centers=[1700000,4500000,7300000,10100000]
    line_y=3300000
    # 主时间线
    s+=hline(i, centers[0]-70000, line_y, centers[3]-centers[0]+140000, NAVY, 33338); i+=1
    phases=[
        ("Phase 1","✅ 已完成",GREEN,WHITE,["调度框架","运营优化 Agent","Vue 仪表盘","基础触发引擎"]),
        ("Phase 2","✅ 已完成",GREEN,WHITE,["能效监测模块","逐级分解模型","根因推理引擎","知识库系统"]),
        ("Phase 3","◌ 规划中",BLUE,WHITE,["工作流编排引擎","LangGraph DAG","Agent 协同调度","Meta2d 升级"]),
        ("Phase 4","◌ 规划中",GRAY,WHITE,["权限管理","多机组支持","并发优化","安全合规"]),
    ]
    for idx,(ph,st,col,tc,details) in enumerate(phases):
        cx=centers[idx]
        # 节点圆
        s+=oval(i, cx-320000, line_y-320000, 640000,640000, col,[str(idx+1)],WHITE,2000); i+=1
        # 上方阶段名
        s+=rect(i, cx-1100000,1700000,2200000,760000, col,[ph,st],tc,1500); i+=1
        # 下方明细
        s+=rect(i, cx-1150000,3750000,2300000,2050000, LBLUE,details,NAVY,1180,bold=False,algn="l",line=col); i+=1
    return s

def main():
    for fn,title,builder in [
        ("slide13.xml","总体架构",diagram_arch),
        ("slide16.xml","能效监测体系",diagram_eff),
        ("slide17.xml","逐级分解与根因推理",diagram_root),
        ("slide19.xml","阶段成果与路线图",diagram_road),
    ]:
        xml=slide(title, builder())
        with open(os.path.join(OUT,fn),"w",encoding="utf-8") as f:
            f.write(xml)
        print(f"wrote {fn}  ({len(xml)} bytes)")

if __name__=="__main__":
    main()
