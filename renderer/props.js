/* Properti cerita dengan z-index eksplisit, anti melayang, & joran terkunci ke koordinat tangan */
(function () {
  window.drawKresek = function (ctx, x, y, type, scale) {
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(scale || 1, scale || 1);
    const isEssen = type === "essen";
    const fill = isEssen ? "#fca5a5" : "#f8fafc";
    const labelBg = isEssen ? "#dc2626" : "#1d4ed8";
    const labelText = isEssen ? "ESSEN!" : "ARSIP RT";

    ctx.strokeStyle = "#172033";
    ctx.lineWidth = 6;
    ctx.fillStyle = fill;
    ctx.beginPath();
    ctx.moveTo(-26, -24);
    ctx.quadraticCurveTo(-22, -62, -6, -62);
    ctx.lineTo(-4, -24);
    ctx.moveTo(4, -24);
    ctx.quadraticCurveTo(22, -62, 26, -62);
    ctx.lineTo(28, -24);
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(-36, -24);
    ctx.quadraticCurveTo(-50, 26, -34, 62);
    ctx.lineTo(34, 62);
    ctx.quadraticCurveTo(50, 26, 36, -24);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = labelBg;
    ctx.fillRect(-32, 4, 64, 28);
    ctx.fillStyle = "#ffffff";
    ctx.font = "900 13px DejaVu Sans, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(labelText, 0, 23);
    ctx.restore();
  };

  window.drawAttachedRod = function (ctx, handX, handY, mode, t) {
    ctx.save();
    ctx.translate(handX, handY);
    const bend = mode === "strike" ? 115 + Math.sin(t * 28) * 26 : mode === "cast" ? -35 : 16;
    const tipX = mode === "strike" ? 270 : mode === "cast" ? 255 : 290;
    const tipY = mode === "strike" ? -90 + bend : mode === "cast" ? -290 : -155 + Math.sin(t * 4) * 8;

    ctx.strokeStyle = "#78350f";
    ctx.lineWidth = 14;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(-38, 18);
    ctx.lineTo(26, -12);
    ctx.stroke();

    ctx.strokeStyle = "#172033";
    ctx.lineWidth = 7;
    ctx.beginPath();
    ctx.moveTo(22, -10);
    ctx.quadraticCurveTo(160, -210, tipX, tipY);
    ctx.stroke();

    ctx.fillStyle = "#fbbf24";
    ctx.strokeStyle = "#172033";
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.arc(10, 4, 18, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();

    ctx.strokeStyle = "rgba(255,255,255,0.85)";
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(tipX, tipY);
    ctx.lineTo(tipX + (mode === "strike" ? 40 : 12), tipY + 240);
    ctx.stroke();
    ctx.restore();
  };

  window.drawSceneProps = function (ctx, props, t, layer) {
    if (!props) return;
    const hasTable = props.includes("meja_teras") || props.includes("meja_rw");
    const hasMotor = props.includes("motor_ojol");
    const hasLapak = props.includes("lapak_pancing");

    if (layer === "back") {
      if (hasTable) {
        const isRw = props.includes("meja_rw");
        ctx.fillStyle = isRw ? "#78350f" : "#a16207";
        ctx.strokeStyle = "#172033";
        ctx.lineWidth = 7;
        ctx.fillRect(360, 1210, 360, 42);
        ctx.strokeRect(360, 1210, 360, 42);
        ctx.fillRect(390, 1252, 26, 155);
        ctx.fillRect(664, 1252, 26, 155);
        if (isRw && props.includes("botol_essen")) {
          ctx.fillStyle = "#ef4444";
          ctx.fillRect(516, 1138, 48, 72);
          ctx.strokeRect(516, 1138, 48, 72);
          ctx.fillStyle = "#fef08a";
          ctx.fillRect(522, 1160, 36, 26);
        }
      }
      if (hasLapak) {
        ctx.fillStyle = "#92400e";
        ctx.strokeStyle = "#172033";
        ctx.lineWidth = 6;
        ctx.fillRect(140, 1340, 380, 36);
        ctx.strokeRect(140, 1340, 380, 36);
      }
      if (hasMotor) {
        ctx.save();
        ctx.translate(800, 1320);
        ctx.fillStyle = "#0f172a";
        ctx.beginPath();
        ctx.arc(-80, 75, 48, 0, Math.PI * 2);
        ctx.arc(86, 75, 48, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = "#16a34a";
        ctx.strokeStyle = "#172033";
        ctx.lineWidth = 7;
        ctx.beginPath();
        ctx.roundRect(-95, -20, 185, 82, 20);
        ctx.fill();
        ctx.stroke();
        ctx.restore();
      }
    }

    if (layer === "front") {
      if (props.includes("ember_umpan")) {
        ctx.fillStyle = "#2563eb";
        ctx.strokeStyle = "#172033";
        ctx.lineWidth = 6;
        ctx.beginPath();
        ctx.moveTo(485, 1320);
        ctx.lineTo(500, 1410);
        ctx.lineTo(585, 1410);
        ctx.lineTo(600, 1320);
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
      }

      if (props.includes("kresek_proposal") && !props.includes("proposal_kertas")) {
        const py = hasTable ? 1152 : hasMotor ? 1310 : hasLapak ? 1328 : 1310;
        const px = hasTable ? 455 : hasMotor ? 470 : hasLapak ? 640 : 460;
        window.drawKresek(ctx, px, py + Math.sin(t * 3) * 2.5, "proposal", 0.92);
      }
      if (props.includes("kresek_essen")) {
        const ey = hasTable ? 1152 : hasMotor ? 1295 : 1310;
        const ex = hasTable ? 610 : hasMotor ? 590 : 610;
        window.drawKresek(ctx, ex, ey + Math.cos(t * 3) * 2.5, "essen", 0.92);
      }

      if (props.includes("ikan_babon")) {
        ctx.save();
        ctx.translate(610, 1170 + Math.sin(t * 10) * 14);
        ctx.rotate(-0.18 + Math.sin(t * 8) * 0.08);
        ctx.fillStyle = "#475569";
        ctx.strokeStyle = "#172033";
        ctx.lineWidth = 8;
        ctx.beginPath();
        ctx.ellipse(0, 0, 145, 58, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        ctx.beginPath();
        ctx.moveTo(125, 0);
        ctx.lineTo(195, -52);
        ctx.lineTo(195, 52);
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "#ffffff";
        ctx.beginPath();
        ctx.arc(-86, -14, 15, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "#0f172a";
        ctx.beginPath();
        ctx.arc(-90, -14, 7, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }
    }
  };
})();
