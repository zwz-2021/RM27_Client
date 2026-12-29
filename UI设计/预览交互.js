"use strict";

// 本页面仅使用离线样例。所有按钮只改变本页状态，不访问客户端与设备。
const targets = {
    heavy: { name: "重装", seat: "重装席", id: 1, task: "装配与资源" },
    one: { name: "步兵 1", seat: "步兵席", id: 3, task: "只读辅助屏" },
    two: { name: "步兵 2", seat: "步兵席", id: 4, task: "只读辅助屏" },
    command: { name: "指挥手", seat: "指挥席", id: 6, task: "战术地图" }
};
const views = {picker:"选机", heavy:"重装", one:"步兵 1", two:"步兵 2", command:"指挥手", grid:"总览"};
const descriptions = {
    picker: ["选择连接对象", "先选阵营和对象。页顶可直接查看各席位。"],
    heavy: ["重装", "切换右上场景预览到区和战亡。P 查看设备，Esc 收起面板。"],
    one: ["步兵 1", "点击「机器人」查看性能，按 M 展开只读地图。"],
    two: ["步兵 2", "此场景的允许发弹量为 0。按 M 查看地图，按 P 核对实收编号。"],
    command: ["指挥手", "地图点选仅查看坐标。新建草稿后再选点，Esc 放弃草稿。"],
    grid: ["界面总览", "选机、重装、步兵、指挥手。点页顶的席位进入对应图稿。"]
};
const faultCases = {empty:"等待图传", stale:"图传过期", wrong:"身份不符"};
const heavyCases = {
    live:"正常行驶", zone:"装配区 · RFID", supply:"补给区 · RFID", down:"战亡待复活",
    manual:"检卡信息待核", unplugged:"控制器未连接", ...faultCases
};
const panelKeys = {assembly: "G", supply: "B", respawn: "R"};
const panelTitles = {assembly:"科技核心装配", supply:"资源补给", respawn:"复活"};
const $ = id => document.getElementById(id);
const workspace = $("workspace");
const inf = v => v.page === "one" || v.page === "two";
const team = v => v.blue ? "蓝方" : "红方";
const env = v => v.sim ? "模拟" : "正式";
const slot = (v,i) => i + (v.blue ? 100 : 0);
const label = (v,key) => `${team(v)} · ${targets[key].name} · ${targets[key].seat} · 编号 ${slot(v,targets[key].id)}`;
const data = (key,value) => `<div class="data"><span>${key}</span><span>${value}</span></div>`;
const divider = '<div class="rule"></div>';
const grow = '<div class="spacer"></div>';
const dot = '<i class="statusDot"></i>';
const img = (name,css="") => `<img class="${css}" src="素材/${name}.png" alt="" draggable="false">`;
const button = (action,text,style="",disabled=false,selected=null) =>
    `<button type="button" data-do="${action}" class="${style}"${disabled?" disabled":""}${selected===null?"":` aria-pressed="${selected}"`}>${text}</button>`;

function snapshot(page,blue=false,sim=true,granted=true) {
    return {
        page,blue,sim,granted,object:"",state:"live",detail:false,tab:0,expanded:false,
        panel:"",log:"",level:0,checked:false,receipt:0,aim:true,
        point:null,edit:false,scope:"",kind:"",radar:false
    };
}
let s = snapshot("picker",false,false,false);

// 队图接口。同目录 1×1 的透明文件表示未提供队图，原位替换即可。
const heavyPhoto = new Image();
heavyPhoto.alt = "";
heavyPhoto.draggable = false;
function mountTeamPhoto() {
    if (heavyPhoto.naturalWidth<=1) return;
    for (const holder of workspace.querySelectorAll("[data-heavy-photo]")) {
        holder.replaceChildren(heavyPhoto.cloneNode());
        holder.parentElement.classList.add("hasPhoto");
    }
}
heavyPhoto.addEventListener("load",mountTeamPhoto);
heavyPhoto.src = "./重装.png";

function glyph(name) {
    const paths = {
        map: '<path d="m2 6 6-3 8 3 6-3v15l-6 3-8-3-6 3Zm6-3v15m8-12v15M4 13l2-2m4 1 3 2m5-3 2-2"/>',
        link: '<rect x="2" y="4" width="20" height="13" rx="1.5"/><path d="M8 20h8m-4-3v3m-5-9 3 3 6-6"/>',
        video: '<rect x="2" y="6" width="14" height="12" rx="2"/><path d="m16 10 6-3v10l-6-3z"/>',
        pad: '<path d="M8 7h8c3 0 4 2 5 6l1 4c.6 4-3 4-5 1l-2-2H9l-2 2c-2 3-5.6 3-5-1l1-4c1-4 2-6 5-6ZM7.5 10v4m-2-2h4m6-1h.2m2 2h.2M12 7V4l3-2"/>',
        gear: '<path d="m9 4 .7-2h4.6l.7 2 2 1.3 2.2-.5 2.3 4-1.6 1.6v3.2l1.6 1.6-2.3 4-2.2-.5-2 1.3-.7 2H9.7L9 20l-2-1.3-2.2.5-2.3-4 1.6-1.6v-3.2L2.5 8.8l2.3-4 2.2.5Z"/><circle cx="12" cy="12" r="3.5"/>'
    };
    return `<svg class="uiIcon" viewBox="0 0 24 24" aria-hidden="true">${paths[name]}</svg>`;
}
function seatArt(v,key) {
    if (key==="heavy") return '<span class="seatImage" data-heavy-photo></span>';
    return `<span class="seatImage">${key==="command" ? glyph("map") : img(`${v.blue?"blue":"red"}_teammate_avatar_soldier`)}</span>`;
}
function addresses(v) {
    const server = v.sim ? "127.0.0.1" : "192.168.12.1";
    const local = v.sim ? "127.0.0.1" : "192.168.12.2";
    return data("MQTT 服务器",`<span class="mono">${server}:3333</span>`)
        +data("UDP 本机监听",`<span class="mono">${local}:3334</span>`);
}
function picker(v) {
    const selected = targets[v.object];
    const readOnly = selected?.seat === "步兵席";
    const summary = selected ?
        `${data("接入",`${team(v)} · ${selected.seat} · ${slot(v,selected.id)}`)}
         ${data("操作权限",readOnly?"只读辅助屏":"未登记 · 仅接收")}${divider}${addresses(v)}` :
        `<p class="dim">尚未选择连接对象</p>${divider}${addresses(v)}`;
    const roles = Object.entries(targets).map(([key,t]) => button("pick-"+key,
        `<strong>${t.name}</strong><small>${t.task}</small>${seatArt(v,key)}`,"",false,v.object===key)).join("");
    return `<div class="lobby"><div class="wordmark">RM27<span>自定义终端</span></div>
        <section class="picker">
            <div class="row settingsTitle"><h2>连接设置</h2>${grow}<span>${dot}未连接</span></div>
            <div class="columns">
                <div class="column"><h3>环境</h3><div class="pick-group">
                    ${button("official","正式","",false,!v.sim)}${button("sim","模拟","",false,v.sim)}</div>
                    <h3>阵营</h3><div class="pick-group">
                    ${button("red","<i class='teamMark red'></i>红方","teamRed",false,!v.blue)}
                    ${button("blue","<i class='teamMark blue'></i>蓝方","teamBlue",false,v.blue)}</div></div>
                <div class="column"><h3>选择连接对象</h3><div class="choices">${roles}</div></div>
                <div class="summary column"><h3>连接信息</h3>${summary}</div>
            </div>
            <div class="actions">${button("detail","高级设置","",!selected)}${button("enter","连接","primary",!selected)}</div>
        </section></div>`;
}

// 同一份样例维护顶部队列和本机血量，切换战亡时同时失去血量。
function units(v,blue) {
    const hp = blue ? [326,219,163,188] : [368,278,156,174];
    if (blue===v.blue && v.page==="heavy" && v.state==="down") hp[0]=0;
    return [1,3,4,7].map((id,i)=>({id, hp:hp[i], max:[450,300,250,200][i]}));
}
function unitIcon(side,id) {
    if (id===1) return '<span class="role heavyName face">重装</span>';
    return img(side+(id===7?"_guard_avatar":"_teammate_avatar_soldier"),"role");
}
function wing(v,blue) {
    const side=blue?"blue":"red";
    const base=blue?7270:8450;
    const roster=units(v,blue).map(({id,hp,max})=>`<div class="unit" aria-label="${blue?"蓝方":"红方"} ${id} 号，血量 ${hp}">
        ${img(side+"_teammate_bg","hull")}
        <b class="id face">${id+(blue?100:0)}</b><span class="health face">${hp}</span>
        ${unitIcon(side,id)}<i class="fill" style="--fill:${68*hp/max}px"></i></div>`).join("");
    return `<div class="wing${blue?" away":""}">
        <div class="tower">${img(side+"_outpost_avatar")}</div>
        <div class="post"><span class="face">前哨站</span><b class="face">${blue?510:780}</b></div>
        <div class="base" style="--loss:${100-base/100}%" aria-label="${blue?"蓝方":"红方"}基地血量 ${base}">
            ${img(side+"_base_blood_middle","face")}${img(side+"_base_blood_top_full","face gauge")}
            <b class="face">${base}</b>
        </div>
        ${img(side+"_team_logo","teamBadge face")}<div class="roster">${roster}</div></div>`;
}
function board(v) {
    return `<div class="board">
        <div class="clock"><div class="round">Round 2/3</div>
            <span class="score">1</span><div class="remaining">03:42</div><span class="score">0</span></div>
        ${wing(v,false)}${wing(v,true)}
        <div class="funds"><span>840</span>${img("ic_gold_2x")}<span>比赛中</span></div>
    </div>`;
}
function connection(v) {
    const wrong = v.state==="wrong";
    const noFrame = v.state==="empty", old = v.state==="stale";
    const id=slot(v,targets[v.page].id);
    const reported=wrong?(v.blue?3:104):id;
    return {
        id,reported,
        video:wrong?"身份待核":noFrame?"等待首帧":old?"图传过期":"图传更新",
        videoOK:!wrong && !old && !noFrame,
        count:v.page==="heavy"?"15/15":"19/19",
        controller:!wrong && v.state!=="unplugged",
        identity:wrong?`预期 ${id}，收到 ${reported}`:`实收 ${reported} · 已匹配`
    };
}
function equipment(v) {
    const c=connection(v);
    const icon=(kind,text,ok=true)=>`<button type="button" class="device ${kind}${ok?"":" offline"}"
        aria-label="${text}" data-do="detail">${glyph(kind)}<span class="deviceTip">${text}</span></button>`;
    const controller=v.page==="heavy"?icon("pad",c.controller?"控制器 · 串口已连接":"控制器 · 串口未连接",c.controller):"";
    return `<div class="equipment" role="group" aria-label="设备与运行信息">
        ${icon("link","MQTT 在线 · 订阅 "+c.count)}${icon("video",c.video,c.videoOK)}
        ${controller}${icon("gear","运行信息 · P")}</div>`;
}
function sessionFoot(v) {
    const c=connection(v);
    const target=targets[v.page];
    const role=inf(v)?target.name+" · 步兵席":target.seat;
    return `<div class="sessionFoot"><span class="badge">${env(v)} · 示意</span>
        <span class="label">${team(v)} · ${role} · ${c.id}</span>${inf(v)?'<span class="only">只读</span>':""}
        <span class="${v.state==="wrong"?"attention":"quiet"}">${c.identity}</span>${grow}
        ${!c.videoOK?`<span class="attention">${c.video}</span>`:""}
        ${button("detail","P　运行信息","plain")}${button("back","断开并重选","plain")}</div>`;
}

function arena(v) {
    return `<div aria-label="图传示意" class="view${v.state==="stale"?" old":v.state==="empty"?" empty":""}"></div>`;
}
function reticle() {
    return `<div class="reticle" aria-label="中心参考线示意">
        <svg viewBox="0 0 525 380" aria-hidden="true">
            <path d="M70 10A263 263 0 0 0 70 370M455 10A263 263 0 0 1 455 370"/>
        </svg>${img("crosshair_middle")}</div>`;
}
function vitals(v) {
    const heavy=v.page==="heavy";
    const second=v.page==="two";
    const {hp,max}=units(v,v.blue).find(r=>r.id===targets[v.page].id);
    const name=v.blue?"blue":"red";
    const avatar=heavy ? `${img(name+"_statusbar_avatar_empty")}<span class="localId">
        <b>${slot(v,1)}</b><span>重装</span></span><span class="photoSlot" data-heavy-photo></span>` :
        img(name+"_statusbar_avatar_infantry");
    const down=v.state==="down";
    const temp=second?"31.2 / 190":"63.5 / 72";
    const level=heavy?"等级 5　·　42 mm 安装未获准":`步兵 ${second?2:1}　·　等级 ${second?3:5}`;
    const status=down?"战亡　·　复活进度 12 / 25":level;
    const extra=heavy?"":`<div class="ammo">允许发弹量<b class="num">${second?"0 发":"63 发"}</b>
        热量 / 上限<b class="num">${temp}</b></div>
        <div class="rune">大机关　正在激活　·　已激活 2 臂</div>`;
    const heat=heavy?"":`<div class="track heat" aria-label="热量 ${temp}"><i style="width:${second?16:88}%"></i></div>`;
    return `<div class="vitals" aria-label="本机血量 ${hp} / ${max}">
        <div class="above">${status}</div><div class="avatar">${avatar}</div>
        <div class="life" style="--loss:${100-100*hp/max}%">
            ${img(name+"_statusbar_blood_background")}${img(name+"_statusbar_blood_slid","value")}
            <b class="num">${hp} / ${max}</b></div>
        ${down?"":`<div class="aux"><div class="track energy" aria-label="缓冲能量"><i style="width:${second?40:70}%"></i></div>${heat}</div>
            <span class="joules">${second?"24 J":"42 J"}</span>`}</div>${extra}`;
}
function messages(v) {
    const robot=inf(v)?`性能同步 · 只读<br>底盘　血量优先<br>发射机构　${v.page==="one"?"冷却":"爆发"}优先`:
        `重装等级 5<br>${v.state==="down"?"战亡 · 等待复活":"42 mm 安装权限 · 未获准"}<br>${heavyCases[v.state]}`;
    const system=`MQTT 在线 · 订阅 ${connection(v).count}<br>${connection(v).identity}<br>${connection(v).video}`;
    return `<div class="logs">${button("log-system","系统","",false,v.log==="system")}
        ${button("log-robot","机器人","",false,v.log==="robot")}
        ${v.log?`<div class="logPane">${v.log==="system"?system:robot}</div>`:""}</div>`;
}

// 评审场景模拟独立的区域检卡和待复活通知，绝不把 RFID 模块在线当成检卡。
function opportunity(v) {
    if (v.page!=="heavy" || v.detail) return "";
    switch(v.state) {
        case "zone":
        case "manual": return "assembly";
        case "supply": return "supply";
        case "down": return "respawn";
        default: return "";
    }
}
function canOpen(v,key) {
    if (v.page!=="heavy" || v.state==="wrong" || v.detail) return false;
    if (key==="supply") return v.state!=="down";
    return key===opportunity(v);
}
function heavyPrompt(v) {
    const key=opportunity(v);
    if (!key) return "";
    const lead={
        zone:"装配区 · RFID",supply:"补给区 · RFID",down:"战亡 · 12 / 25",manual:"检卡待核"
    }[v.state];
    const title={assembly:v.receipt?"查看装配回执":"打开装配",supply:"打开补给",respawn:"查看复活"}[key];
    return `<button type="button" class="prompt ${key}" data-do="task-${key}" aria-keyshortcuts="${panelKeys[key]}">
        <small>${lead}</small><kbd>${panelKeys[key]}</kbd>${title}</button>`;
}
function assembly(v) {
    let status=v.state==="manual"?"装配区未同步 · 请现场核实":"已检到装配区卡 · 核实增益点";
    const intro=`<p class="taskMeta">${status}</p>${data("核心位置","初始位置")}${data("放入 / 平移 / 旋转","尚未开始")}
        ${data("可选上限","2 级")}${divider}`;
    if (!v.granted) return intro+'<div class="callout">未登记装配许可。核实授权后断开并重选。</div>';
    if (v.receipt) return `${intro}<small>本机请求　#24</small><p class="result">开始装配 · ${v.receipt} 级</p>
        ${data("传输",'<span class="teal">MQTT 已确认</span>')}${data("业务",'<span class="warn">待同步</span>')}${divider}
        <small>本局最近装配结果</small><p class="result">成功</p><div class="hint">通知未带请求号，无法关联到本次操作。</div>
        ${button("reset","回到核对示例","wide")}`;
    const choices=[1,2,3,4].map(n=>button("level-"+n,n+" 级","",n>2,v.level===n)).join("");
    return `${intro}<strong>选择本次难度</strong><div class="levels">${choices}</div>
        <p class="hint">3、4 级超过本次可选上限。</p>${divider}
        ${v.level?`<p>核对开始装配 · ${v.level} 级</p>
        <label class="check"><input id="checked" type="checkbox" ${v.checked?"checked":""}>已核实增益点与现场条件</label>`:
        '<p class="hint">选中难度后，核实装配区已激活且对方未占用该档。</p>'}
        ${button("report",v.level?`开始装配 · ${v.level} 级（示意）`:"请先选择难度","primary wide",!v.level||!v.checked)}`;
}
function resources(v) {
    const atBase=v.state==="supply";
    return `<p class="taskMeta">${atBase?"已检到补给区卡 · 核实增益点":"远程补给 · 先核对脱战状态"}</p>
        ${data("剩余金币","840")}${data("本机血量",v.blue?"326 / 450":"368 / 450")}
        ${divider}${data("普通兑换",atBase?"17 / 42 mm":"需在补给区")}
        ${data("远程补弹","17 / 42 mm")}${data("远程回血","费用待核")}${divider}
        <p class="hint">本机未登记资源操作许可。可以查看实收值，不能提交申请。</p>`;
}
function respawn() {
    return `<p class="taskMeta">战亡 · 等待复活</p>${data("读条进度","12 / 25")}
        <div class="progress" role="progressbar" aria-label="复活读条" aria-valuenow="12" aria-valuemin="0" aria-valuemax="25"><i style="width:48%"></i></div>
        ${data("免费复活","读条未完成")}${data("立即复活","报价待核")}${data("现有金币","840")}${divider}
        <p class="hint">示例未登记复活许可。打开面板不消费金币。</p>`;
}
function heavyTask(v) {
    if (!v.panel) return heavyPrompt(v);
    const render={assembly, supply:resources, respawn};
    const title=panelTitles[v.panel];
    return `<section class="heavyOverlay plate" aria-label="${title}">
        <div class="taskTitle row"><h2>${title}</h2>${grow}${button("dismiss","收起　Esc")}</div>
        ${render[v.panel](v)}</section>`;
}
function videoSeat(v) {
    const panel = inf(v) ? `<div class="mapSmall">
        ${button("expand",field(v,true)+'<span class="mapHint">M　只读地图</span>',"plain")}</div>`:heavyTask(v);
    const validFrame=!["empty","stale","down"].includes(v.state);
    const warning=v.state==="stale"?'<div class="warningFrame"></div><div class="notice">旧画面 · 图传已过期</div>':
        v.state==="empty"?'<div class="notice">尚无视频 · 等待首帧</div>':"";
    return `${arena(v)}${validFrame && v.aim?reticle():""}${messages(v)}${vitals(v)}${panel}${warning}`;
}

function field(v,small=false) {
    const tint=v.blue?"#63baff":"#ff5856";
    const locate=(x,y)=>[v.blue?896-x:x,v.blue?480-y:y];
    const [mx,my]=locate(507,205);
    const [px,py]=v.page==="two"?[260,112]:[185,307];
    const id=inf(v)?slot(v,targets[v.page].id):slot(v,7);
    const teamLabel=inf(v)?`本机 ${id}`:`哨兵 ${id}`;
    const rotate=v.blue?"rotate(180 448 240)":"";
    const point=v.point&&!small?locate(v.point[0]*32,480-v.point[1]*32):null;
    const base=(blue,x)=>`<image href="素材/${blue?"blue":"red"}_map_base.png" x="${x}" y="201" width="71" height="78"/>`;
    return `<svg aria-label="${small?"只读小地图":"场地示意，点选查看场地坐标"}" ${small?"":'class="field" data-field="yes"'}
            viewBox="0 0 896 480" xmlns="http://www.w3.org/2000/svg">
        <g transform="${rotate}">
            <image href="素材/minimap_bg.png" width="896" height="480" preserveAspectRatio="none"/>
            ${base(false,15)}${base(true,810)}
            ${inf(v)?'<path d="M152 297L195 254 265 254 348 175 407 175" fill="none" stroke="#75f4da" stroke-width="5" stroke-dasharray="13 9"/>':""}
            ${v.radar?'<g fill="#07131c" stroke="#e8f4fc" stroke-width="3"><path d="M667 323l10 10-10 10-10-10Z"/><path d="M742 117l10 10-10 10-10-10Z"/></g>':""}
        </g>
        ${small?"":`<g font-size="16" fill="#f0f7f9" stroke="#0a1118" stroke-width="3" paint-order="stroke">
            <text x="18" y="29">${team(v)}视角</text>
            <text x="876" y="29" text-anchor="end">示意底图　28 × 15 m</text>
            <text x="${v.blue?874:18}" y="${v.blue?57:455}" text-anchor="${v.blue?"end":"start"}">原点 (0, 0)</text>
            <text x="51" y="303" text-anchor="middle">己方基地</text><text x="845" y="303" text-anchor="middle">对方基地</text></g>`}
        <g transform="translate(${mx} ${my})">
            <path d="M0-18 18 0 0 18-18 0Z" fill="#593d1c" stroke="#ffcc64" stroke-width="3"/>
            <circle r="4" fill="#ffcc64"/>
            ${small?"":'<rect x="23" y="-17" width="106" height="34" fill="#261d11"/><text x="33" y="6" fill="#ffda93">实收 · 防御</text>'}
        </g>
        <g transform="translate(${px} ${py})">
            <circle r="${small?29:22}" fill="#0e1822" stroke="${tint}" stroke-width="4"/>
            <path transform="rotate(38)" d="M0 -18L13 15 0 9 -13 15Z" fill="${tint}"/>
            ${small?"":`<rect x="28" y="-17" width="101" height="34" fill="#091622"/>
                <text x="39" y="6" font-weight="600" fill="white">${teamLabel}</text>`}
        </g>
        ${point?`<g transform="translate(${point.join(" ")})"><circle r="18" fill="#0a152166" stroke="#fff" stroke-dasharray="5 4" stroke-width="2.5"/>
            <path d="M-25 0H-10M10 0H25M0-25V-10M0 10V25" stroke="#fff" stroke-width="2"/></g>`:""}
    </svg>`;
}

function mainMap(v) {
    const name = inf(v)?`本机 ${slot(v,targets[v.page].id)}`:`己方哨兵 ${slot(v,7)}`;
    const toolbar = inf(v)?button("collapse","收回小地图","fieldNav"):button("example","查看示例点","fieldNav");
    const pos = v.point ? `<span class="mono">${v.edit?"草稿":"查看"}　${v.point[0].toFixed(2)}, ${v.point[1].toFixed(2)} m</span>` :
        `<span class="mono">点图查看坐标</span>`;
    return `<div class="mapMain plate"><div class="row"><h3>场地地图</h3><small>最近实收 · ${name}</small>${toolbar}</div>
        ${field(v)}<div class="row foot">
        <span style="color:var(--${v.blue?"blue":"red"})">▲ ${name}</span>
        <span><i class="symbol pin"></i>实收标记</span>${inf(v)?'<span class="teal">┄ 哨兵路径</span>':""}
        <span><i class="symbol draft"></i>${v.edit?"本地草稿":"本地点选"}</span>${pos}</div></div>`;
}

function tabs(v,keys) {
    return `<div class="tabs">${keys.map((name,i)=>button("tab-"+i,name,"",false,i===v.tab)).join("")}</div>`;
}

function selectRow(id,title,items,chosen) {
    const value = ["未选",...items].map((x,i)=>`<option value="${i?x:""}" ${x===chosen?"selected":""}>${x}</option>`).join("");
    return `<label>${title}<select id="${id}">${value}</select></label>`;
}
function mapPanel(v) {
    if (inf(v)) return `<div class="subhead"><h2>只读地图</h2><small>步兵辅助屏</small></div>
        ${data("视角",team(v))}${data("位置归属",`本机 ${slot(v,targets[v.page].id)}`)}${data("最近标记","防御 · 坐标")}${divider}
        <p class="hint">点图只查看场地坐标。切回图传时清除本地点选和雷达显示偏好。</p>
        <div class="actions">${button("example","查看示例点")}${button("radar",v.radar?"隐藏雷达":"显示雷达","",false,v.radar)}</div>`;
    const top = `<div class="row"><h2>指挥手</h2>${grow}<span class="tag">接入 ${slot(v,6)}</span></div>${tabs(v,["标记","哨兵","飞镖"])}`;
    const monitor = `${grow}<div class="videoLabel">指挥席图传 · 图源待核</div>
        <div class="miniVideo">${arena(v)}${v.state==="stale"?'<div class="notice">⚠　旧画面 · 图传已过期</div>':""}</div>`;
    if (v.tab === 1) return top+`${data("己方哨兵",slot(v,7))}${data("实收方式","半自动")}${data("当前姿态","移动")}
        ${data("强化 / 弱化","否 / 否")}${divider}<p class="hint">已过赛前选择时段。当前未登记赛中干预许可。</p>${monitor}`;
    if (v.tab === 2) return top+`${data("闸门状态","关闭")}${data("实际目标","前哨站")}${data("实际剩余机会","待核实")}
        ${divider}<p class="hint">未登记飞镖操作许可。目标、开闸与发射确认分别核对。</p>${monitor}`;
    if (v.edit) {
        const point = v.point?`${v.point[0].toFixed(2)}, ${v.point[1].toFixed(2)} m`:"未选";
        const complete = v.kind && v.scope && v.point;
        return top+`<div class="subhead">坐标标记草稿<small>仅作预览</small></div>
            ${selectRow("scope","范围",["广播不含哨兵","广播含哨兵"],v.scope)}
            ${selectRow("kind","类型",["攻击","防御","警戒"],v.kind)}
            ${data("目标坐标",point)}
            ${divider}<div class="hint">本例只展示广播与坐标。点击场地只改变白色虚线点，实收标记保持不变。</div>${grow}
            <div class="callout">${complete?`${v.scope} · ${v.kind}<br>${point}<br>核对完成，未发送。`:"请选择接收范围、标记类型和地图坐标。"}</div>
            <div style="height:12px"></div>${button("cancelDraft","放弃草稿","wide")}`;
    }
    return top+`${data("最近实收","防御")}${data("接收范围","广播含哨兵")}${data("实收坐标","15.84, 8.59 m")}${divider}
        <p class="hint">${v.granted?"查看与草稿分开。点图只读坐标，进入草稿后再选目标。":"本机未登记标记许可，仅能查看实收标记。"}</p>
        <div style="height:12px"></div>${button("draft","新建标记草稿","primary wide",!v.granted)}${monitor}`;
}

function detail(v) {
    const pickerMode=v.page==="picker";
    const who=pickerMode?v.object:v.page;
    const c=pickerMode?null:connection(v);
    const heavy=who==="heavy";
    const imageControls=`${data("视频",c?.video || "未开始接收")}
        ${inf(v)||heavy?button("aim",v.aim?"隐藏中心参考线":"显示中心参考线","wide",false,v.aim):""}
        <small>参考线仅用于构图，实机需按相机标定。</small>`;
    const controller=c?`${data("控制器串口",c.controller?"已连接":"未连接")}${data("输入",c.controller?"已收到字节":"未收到")}
        ${data("上行","未启用")}<small>串口接通与控制上行分开显示。</small>`:"";
    const body=pickerMode?`
        <div class="column"><h3>接入身份</h3>${data("环境",env(v))}${data("阵营",team(v))}
            ${data("接入编号",slot(v,targets[who].id))}</div>
        <div class="column"><h3>连接参数</h3>${addresses(v)}</div>
        <div class="column"><h3>访问范围</h3><p>${targets[who].seat==="步兵席"?"步兵只读，无赛事操作。":"示例未登记操作许可。实际登记前须核实本席授权。"}</p></div>`:`
        <div class="column"><h3>接收自检</h3>${data("MQTT","在线")}${data("订阅",c.count)}
            ${data("身份",c.identity)}${data("图传",c.video)}</div>
        ${heavy?`<div class="column"><h3>控制器</h3>${controller}</div>`:
        `<div class="column"><h3>连接参数</h3>${addresses(v)}</div>`}
        <div class="column"><h3>图传与显示</h3>${imageControls}</div>`;
    const title=pickerMode?"高级设置":"设置面板";
    const exit=pickerMode?"关闭":"P　关闭面板";
    return `<section class="drawer" role="dialog" aria-modal="true" aria-label="${title}">
        <div class="detail"><div class="row settingsTitle"><h2>${title}</h2><span>${label(v,who)}</span>${grow}${button("close",exit,"plain")}</div>
        <div class="columns">${body}</div><div class="actions"><small>${pickerMode?"离线预览不修改本机配置。":"运行信息 · 示意数据"}</small>
        ${grow}${pickerMode?"":button("back","断开并重选")}${button("close","返回","primary")}</div></div>
    </section>`;
}
function renderFrame(v,overview=false) {
    const wrong=v.state==="wrong";
    const fieldMode=v.page==="command" || v.expanded;
    let body;
    if (v.page==="picker") body=picker(v);
    else {
        const error=`<section class="identityError"><p class="warn">身份不符</p>
            <h2>${connection(v).identity}</h2>
            <p class="dim">请核对服务器分发。当前不显示本机画面或地图，赛事操作不可用。</p>
            ${button("back","断开并重选","primary")}</section>`;
        const content=wrong?error:fieldMode?`${mainMap(v)}<div class="side plate">${mapPanel(v)}</div>`:videoSeat(v);
        body=(wrong?"":board(v))+equipment(v)+content+sessionFoot(v);
    }
    const name=v.page==="picker"?"选择连接对象":label(v,v.page);
    return `<div class="sheet" aria-label="${name}"><div class="screen${fieldMode?" fieldScreen":""}" ${overview?"inert":""}>
        ${body}${v.detail?detail(v):""}</div></div>`;
}
function fit() {
    for (const frame of workspace.querySelectorAll(".sheet > .screen")) {
        frame.style.transform=`scale(${frame.parentElement.getBoundingClientRect().width/1280})`;
    }
}
function discard(v) {
    v.point=null;
    v.edit=false;
    v.kind="";
    v.scope="";
    v.level=0;
    v.checked=false;
    v.log="";
    v.panel="";
}
function hintFor(v) {
    if (v.state==="wrong") return "消息在线，身份不符。本机数据、操作入口与旧画面均已撤下。";
    if (v.state==="stale") return "旧画面已标出。比赛数据和图传分别判断时效。";
    if (v.state==="empty") return "等待首帧。按 P 查看连接和设备状态。";
    if (v.page==="heavy") {
        if (v.panel) return "Esc 收起，不执行取消、购买或复活。";
        if (v.state==="zone") return "G 打开装配，Esc 收起。可在页顶切换到正常行驶、补给区或战亡。";
        if (v.state==="supply") return "B 打开补给，Esc 收起。";
        if (v.state==="down") return "R 查看复活条件，按键本身不消费金币。";
        if (v.state==="manual") return "现场检卡信号待核，按 G 可打开核对页。";
        if (v.state==="unplugged") return "右上角手柄带斜线。点击查看串口、输入和上行状态。";
    }
    if (v.page!=="picker" && !inf(v) && !v.granted) return "首次连接未登记操作许可。点击页顶对应席位，可看已登记许可的示例。";
    return descriptions[v.page][1];
}
function renderTools(v) {
    const grid=v.page==="grid";
    $("pages").innerHTML=Object.entries(views).map(([key,value])=>button("go-"+key,value,"",false,v.page===key)).join("");
    const state=$("state");
    state.hidden=grid || v.page==="picker";
    const cases=v.page==="heavy"?heavyCases:{live:"数据正常",...faultCases};
    state.innerHTML=Object.entries(cases).map(([key,name])=>`<option value="${key}">${name}</option>`).join("");
    state.value=v.state;
    $("enlarge").disabled=grid;
    $("explain").innerHTML=`<strong>${descriptions[v.page][0]}</strong><p>${hintFor(v)}</p>`;
}
function show(focus) {
    renderTools(s);
    const grid=s.page==="grid";
    workspace.classList.toggle("gallery",grid);
    if (grid) {
        const pick=snapshot("picker",false,false,false);
        pick.object="one";
        const heavy=snapshot("heavy");
        heavy.state="zone";
        workspace.innerHTML=[pick,heavy,snapshot("one"),snapshot("command",true)].map(v=>renderFrame(v,true)).join("");
    } else {
        workspace.innerHTML=renderFrame(s);
    }
    mountTeamPhoto();
    fit();
    if (s.detail) {
        for (const node of workspace.querySelectorAll(".screen > :not(.drawer)")) node.inert=true;
        focus=focus==="aim"?"aim":"close";
    }
    if (focus) {
        const node=document.querySelector(`[data-do="${focus}"]`) || $(focus);
        if (node) node.focus({preventScroll:true});
    }
}
function openTask(key) {
    if (!canOpen(s,key)) return;
    const closing=s.panel===key;
    discard(s);
    if (!closing) s.panel=key;
    show(closing?"task-"+key:"dismiss");
}
function action(key) {
    const [cmd,arg]=key.split("-");
    if (cmd==="go" && Object.hasOwn(views,arg)) {
        s=snapshot(arg,arg==="two",arg!=="picker",arg!=="picker");
        if (arg==="heavy") s.state="zone";
        show(key);
        return;
    }
    switch (cmd) {
        case "sim": case "official": s.sim=cmd==="sim"; break;
        case "red": case "blue": s.blue=cmd==="blue"; break;
        case "pick": s.object=arg; break;
        case "enter": if (s.object) s=snapshot(s.object,s.blue,s.sim,false); break;
        case "back": s=snapshot("picker",s.blue,s.sim,false); break;
        case "detail": discard(s); s.detail=true; break;
        case "aim": s.aim=!s.aim; break;
        case "close": s.detail=false; key=s.page==="picker"?"detail":"workspace"; break;
        case "task": openTask(arg); return;
        case "dismiss": key="task-"+s.panel; discard(s); break;
        case "log": s.log=s.log===arg?"":arg; break;
        case "level":
            if (s.panel!=="assembly" || !s.granted || s.receipt) return;
            s.level=s.level===+arg?0:+arg;
            s.checked=false;
            break;
        case "report":
            if (s.panel!=="assembly" || !s.granted || !s.level || !s.checked || s.receipt) return;
            s.receipt=s.level;
            s.checked=false;
            s.level=0;
            key="dismiss";
            break;
        case "reset": s.receipt=0; key="dismiss"; break;
        case "tab": discard(s); s.tab=+arg; break;
        case "expand": discard(s); s.expanded=true; key="collapse"; break;
        case "collapse": discard(s); s.expanded=false; s.radar=false; key="expand"; break;
        case "example": s.point=[7,3]; break;
        case "radar": s.radar=!s.radar; break;
        case "draft": discard(s); s.edit=true; key="scope"; break;
        case "cancelDraft": discard(s); key="draft"; break;
        default: return;
    }
    show(key);
}

document.addEventListener("click",event=>{
    const target=event.target.closest("button[data-do]");
    if (target && !target.disabled) {
        action(target.dataset.do);
        return;
    }
    if (event.target.matches(".drawer")) {
        action("close");
        return;
    }
    const surface=event.target.closest("svg[data-field]");
    if (!surface || s.detail || s.page==="grid" || s.state==="wrong") return;
    const rect=surface.getBoundingClientRect();
    const a=(event.clientX-rect.left)/rect.width;
    const b=(event.clientY-rect.top)/rect.height;
    if (a>=0 && a<=1 && b>=0 && b<=1) {
        s.point=[(s.blue?1-a:a)*28,(s.blue?b:1-b)*15];
        show();
    }
});
document.addEventListener("change",event=>{
    const field=event.target;
    if (field.id==="state") {
        const scene=field.value;
        discard(s);
        s.detail=s.expanded=s.radar=false;
        s.receipt=0;
        s.tab=0;
        s.state=scene;
        show("workspace");
        return;
    } else if (field.id==="checked") s.checked=field.checked;
    else if (field.id==="scope" || field.id==="kind") s[field.id]=field.value;
    else return;
    show(field.id);
});
document.addEventListener("keydown",event=>{
    if (event.repeat || event.isComposing || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (event.key==="Escape") {
        if (s.detail) action("close");
        else if (s.log) action("log-"+s.log);
        else if (s.panel) action("dismiss");
        else if (s.edit) action("cancelDraft");
        else if (s.expanded) action("collapse");
        return;
    }
    if (s.page==="picker" || s.page==="grid" || event.target.closest("select,input,textarea,[contenteditable=true]")) return;
    const key=event.key.toUpperCase();
    if (key==="P") {
        event.preventDefault();
        action(s.detail?"close":"detail");
        return;
    }
    if (s.detail || s.state==="wrong") return;
    if (inf(s) && key==="M") {
        event.preventDefault();
        action(s.expanded?"collapse":"expand");
        return;
    }
    if (s.page!=="heavy") return;
    const entry=Object.entries(panelKeys).find(([,shortcut])=>shortcut===key);
    if (!entry || !canOpen(s,entry[0]) || (s.panel && s.panel!==entry[0])) return;
    event.preventDefault();
    openTask(entry[0]);
});
window.addEventListener("blur",()=>{
    if (s.checked || s.level || s.edit || s.panel) {
        discard(s);
        show();
    }
});
$("enlarge").hidden=!document.fullscreenEnabled;
$("enlarge").addEventListener("click",async()=>{
    try {
        await workspace.requestFullscreen();
    } catch {
        $("explain").textContent="当前窗口不支持全屏，请在本机浏览器打开预览。";
    }
});
document.addEventListener("fullscreenchange",fit);
new ResizeObserver(fit).observe(workspace);
show();
