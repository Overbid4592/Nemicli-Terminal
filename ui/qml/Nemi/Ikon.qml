import QtQuick
import QtQuick.Shapes

// Linien-Symbol (24 × 24, Strich 1,8, runde Enden) aus einem SVG-Pfad; `voll` füllt statt zu umranden.
Item {
    id: ikon
    property string name
    property color ton: "white"
    property bool voll: name === "spark" || name === "stop"
    property real strich: 1.8
    implicitWidth: 18
    implicitHeight: 18
    readonly property var pfade: ({
        archive: "M4.5 4h15a1.5 1.5 0 0 1 1.5 1.5v2a1.5 1.5 0 0 1 -1.5 1.5h-15a1.5 1.5 0 0 1 -1.5 -1.5v-2a1.5 1.5 0 0 1 1.5 -1.5zM5 9v9.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V9M10 13h4",
        arrowDown: "M12 5v14M5.5 12.5L12 19l6.5-6.5",
        arrowLeft: "M19 12H5M11.5 5.5L5 12l6.5 6.5",
        arrowUp: "M12 19V5M5.5 11.5L12 5l6.5 6.5",
        bell: "M6 16v-5a6 6 0 0 1 12 0v5l1.5 2h-15zM10 20.5a2.2 2.2 0 0 0 4 0",
        brain: "M12 5a3 3 0 0 0-5.6 1A3.2 3.2 0 0 0 4 9.2a3.3 3.3 0 0 0 .9 5.3A3.2 3.2 0 0 0 8.5 19a3 3 0 0 0 3.5.5zM12 5a3 3 0 0 1 5.6 1A3.2 3.2 0 0 1 20 9.2a3.3 3.3 0 0 1-.9 5.3 3.2 3.2 0 0 1-3.6 4.5 3 3 0 0 1-3.5.5zM12 5v14.5",
        bulb: "M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z",
        check: "M5 12.5l4.5 4.5L19 7.5",
        chevronDown: "M6 9l6 6 6-6",
        chevronLeft: "M15 6l-6 6 6 6",
        chevronRight: "M9 6l6 6-6 6",
        clip: "M20.5 11.5l-8.3 8.3a5.2 5.2 0 0 1-7.4-7.4l8.6-8.6a3.5 3.5 0 0 1 5 5l-8.6 8.6a1.8 1.8 0 0 1-2.5-2.5l7.9-7.9",
        code: "M8.5 8L4.5 12l4 4M15.5 8l4 4-4 4M13.5 5l-3 14",
        compass: "M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0zM15.5 8.5l-2 5-5 2 2-5z",
        compress: "M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5",
        copy: "M11 8.5h7a2.5 2.5 0 0 1 2.5 2.5v7a2.5 2.5 0 0 1 -2.5 2.5h-7a2.5 2.5 0 0 1 -2.5 -2.5v-7a2.5 2.5 0 0 1 2.5 -2.5zM15.5 8.5V6a2.5 2.5 0 0 0-2.5-2.5H6A2.5 2.5 0 0 0 3.5 6v7A2.5 2.5 0 0 0 6 15.5h2.5",
        database: "M4.5 6a7.5 2.8 0 1 0 15 0a7.5 2.8 0 1 0 -15 0zM4.5 6v12c0 1.5 3.4 2.8 7.5 2.8s7.5-1.3 7.5-2.8V6M4.5 12c0 1.5 3.4 2.8 7.5 2.8s7.5-1.3 7.5-2.8",
        download: "M12 4v11M7 10.5l5 5 5-5M5 20h14",
        edit: "M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4",
        eye: "M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12zM9 12a3 3 0 1 0 6 0a3 3 0 1 0 -6 0z",
        file: "M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8zM14 3v5h5",
        gauge: "M4 17a8 8 0 1 1 16 0M12 17l4-5M10.7 17a1.3 1.3 0 1 0 2.6 0a1.3 1.3 0 1 0 -2.6 0z",
        grid: "M6 4h3a2 2 0 0 1 2 2v3a2 2 0 0 1 -2 2h-3a2 2 0 0 1 -2 -2v-3a2 2 0 0 1 2 -2zM15 4h3a2 2 0 0 1 2 2v3a2 2 0 0 1 -2 2h-3a2 2 0 0 1 -2 -2v-3a2 2 0 0 1 2 -2zM6 13h3a2 2 0 0 1 2 2v3a2 2 0 0 1 -2 2h-3a2 2 0 0 1 -2 -2v-3a2 2 0 0 1 2 -2zM15 13h3a2 2 0 0 1 2 2v3a2 2 0 0 1 -2 2h-3a2 2 0 0 1 -2 -2v-3a2 2 0 0 1 2 -2z",
        image: "M6.5 4.5h11a3 3 0 0 1 3 3v9a3 3 0 0 1 -3 3h-11a3 3 0 0 1 -3 -3v-9a3 3 0 0 1 3 -3zM7.4 10a1.6 1.6 0 1 0 3.2 0a1.6 1.6 0 1 0 -3.2 0zM20.5 15.5l-4.5-4.5-8.5 8.5",
        info: "M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0zM12 11v5.5M12 7.6v.4",
        keyboard: "M5 6h14a2.5 2.5 0 0 1 2.5 2.5v7a2.5 2.5 0 0 1 -2.5 2.5h-14a2.5 2.5 0 0 1 -2.5 -2.5v-7a2.5 2.5 0 0 1 2.5 -2.5zM6.5 10h1M10.5 10h1M14.5 10h1M17 10h.5M7 14h10",
        lock: "M7.5 10.5h9a2.5 2.5 0 0 1 2.5 2.5v4.5a2.5 2.5 0 0 1 -2.5 2.5h-9a2.5 2.5 0 0 1 -2.5 -2.5v-4.5a2.5 2.5 0 0 1 2.5 -2.5zM8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5",
        moon: "M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z",
        more: "M4.2 12a1.3 1.3 0 1 0 2.6 0a1.3 1.3 0 1 0 -2.6 0zM10.7 12a1.3 1.3 0 1 0 2.6 0a1.3 1.3 0 1 0 -2.6 0zM17.2 12a1.3 1.3 0 1 0 2.6 0a1.3 1.3 0 1 0 -2.6 0z",
        palette: "M12 3a9 9 0 1 0 0 18c1.2 0 1.8-.8 1.8-1.7 0-1.3-1-1.6-1-2.8 0-1 .8-1.7 1.8-1.7H17a4 4 0 0 0 4-4C21 6.6 17 3 12 3zM6.3 11a1.2 1.2 0 1 0 2.4 0a1.2 1.2 0 1 0 -2.4 0zM8.8 7a1.2 1.2 0 1 0 2.4 0a1.2 1.2 0 1 0 -2.4 0zM13.3 7a1.2 1.2 0 1 0 2.4 0a1.2 1.2 0 1 0 -2.4 0z",
        pen: "M4 20l4.5-1 10-10a2.1 2.1 0 0 0-3-3l-10 10zM14 7l3 3",
        pin: "M9 3.5h6l-1 6.5 3.5 3.5h-11L10 10zM12 13.5v7",
        play: "M8 5.5v13l10.5-6.5z",
        plug: "M9 3v4M15 3v4M7 7h10v4a5 5 0 0 1-10 0zM12 16v5",
        plus: "M12 5v14M5 12h14",
        refresh: "M20 11a8 8 0 1 0-2.3 5.7M20 4.5V11h-6.5",
        restore: "M4 12a8 8 0 1 0 2.3-5.7M4 4.5V10h5.5",
        scale: "M12 3.5v17M7.5 20.5h9M5 7.5h14M11.4 4a0.6 0.6 0 1 0 1.2 0a0.6 0.6 0 1 0 -1.2 0zM5 7.5l-2.6 6a2.9 2.9 0 0 0 5.2 0zM19 7.5l-2.6 6a2.9 2.9 0 0 0 5.2 0z",
        search: "M4 11a7 7 0 1 0 14 0a7 7 0 1 0 -14 0zM20.5 20.5l-4.2-4.2",
        sidebar: "M6 4h12a3 3 0 0 1 3 3v10a3 3 0 0 1 -3 3h-12a3 3 0 0 1 -3 -3v-10a3 3 0 0 1 3 -3zM9.5 4v16",
        sliders: "M4 7h10M18 7h2M4 17h4M12 17h8M14 7a2 2 0 1 0 4 0a2 2 0 1 0 -4 0zM8 17a2 2 0 1 0 4 0a2 2 0 1 0 -4 0z",
        spark: "M12 2.5l2.1 6.4 6.4 2.1-6.4 2.1L12 19.5l-2.1-6.4L3.5 11l6.4-2.1zM17.4 19a1.6 1.6 0 1 0 3.2 0a1.6 1.6 0 1 0 -3.2 0z",
        speaker: "M4 9.5h3.5L12 5.5v13l-4.5-4H4zM15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11",
        stop: "M9 6.5h6a2.5 2.5 0 0 1 2.5 2.5v6a2.5 2.5 0 0 1 -2.5 2.5h-6a2.5 2.5 0 0 1 -2.5 -2.5v-6a2.5 2.5 0 0 1 2.5 -2.5z",
        sun: "M8 12a4 4 0 1 0 8 0a4 4 0 1 0 -8 0zM12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4",
        trash: "M4 7h16M10 11v6M14 11v6M6 7l1 12.5h10L18 7M9 7V4.5h6V7",
        upload: "M12 16V5M7 9.5l5-5 5 5M5 20h14",
        user: "M8 8a4 4 0 1 0 8 0a4 4 0 1 0 -8 0zM4.5 20.5a7.5 7.5 0 0 1 15 0",
        wand: "M4 20L14.5 9.5M13 8l2-2 3 3-2 2zM7 3.5v3M5.5 5h3M18.5 14v3M17 15.5h3",
        x: "M6 6l12 12M18 6L6 18"
    })
    Shape {
        width: 24
        height: 24
        scale: Math.min(ikon.width, ikon.height) / 24
        transformOrigin: Item.TopLeft
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: ikon.voll ? "transparent" : ikon.ton
            strokeWidth: ikon.voll ? 0 : ikon.strich
            fillColor: ikon.voll ? ikon.ton : "transparent"
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: ikon.pfade[ikon.name] || "" }
        }
    }
}
