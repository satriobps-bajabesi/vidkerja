/* Background renderer dengan OVERSCAN BLEED 140px di seluruh tepi (anti strip hitam) */
(function () {
  function drawSkyGradient(ctx, top, bot, x, y, w, h) {
    const g = ctx.createLinearGradient(0, y, 0, y + h);
    g.addColorStop(0, top);
    g.addColorStop(1, bot);
    ctx.fillStyle = g;
    ctx.fillRect(x, y, w, h);
  }

  function drawClouds(ctx, t, yBase, color) {
    ctx.fillStyle = color;
    for (let i = 0; i < 4; i++) {
      const cx = ((i * 360 + t * (16 + i * 3)) % 1560) - 240;
      const cy = yBase + (i % 2) * 70;
      ctx.beginPath();
      ctx.arc(cx, cy, 56, 0, Math.PI * 2);
      ctx.arc(cx + 48, cy - 18, 66, 0, Math.PI * 2);
      ctx.arc(cx + 104, cy, 52, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  window.drawBackground = function (ctx, bgType, t) {
    const B = window.PALETTE.bleed;
    const X = -B, Y = -B, W = 1080 + B * 2, H = 1920 + B * 2;
    const P = window.PALETTE.sky;

    if (bgType === "rumah_rt_pagi" || bgType === "teras_dekat") {
      drawSkyGradient(ctx, P.morningTop, P.morningBot, X, Y, W, H);
      ctx.fillStyle = "#fef08a";
      ctx.beginPath();
      ctx.arc(820, 290, 96, 0, Math.PI * 2);
      ctx.fill();
      drawClouds(ctx, t, 220, "rgba(255,255,255,0.8)");

      ctx.fillStyle = "#b45309";
      ctx.fillRect(X, 740, W, 160);
      ctx.fillStyle = "#f8fafc";
      ctx.fillRect(X, 880, W, 560);
      ctx.fillStyle = "#92400e";
      ctx.fillRect(420, 960, 220, 440);
      ctx.strokeStyle = "#451a03";
      ctx.lineWidth = 10;
      ctx.strokeRect(420, 960, 220, 440);
      ctx.fillStyle = "#166534";
      ctx.fillRect(100, 980, 250, 95);
      ctx.strokeStyle = "#f8fafc";
      ctx.lineWidth = 6;
      ctx.strokeRect(100, 980, 250, 95);
      ctx.fillStyle = "#ffffff";
      ctx.font = "900 32px DejaVu Sans, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("POS RT 08", 225, 1040);
      ctx.fillStyle = "#cbd5e1";
      ctx.fillRect(X, 1380, W, H - 1380);
      ctx.strokeStyle = "#94a3b8";
      ctx.lineWidth = 4;
      for (let gx = X; gx < X + W; gx += 120) {
        ctx.beginPath();
        ctx.moveTo(gx, 1380);
        ctx.lineTo(gx, Y + H);
        ctx.stroke();
      }
      return;
    }

    if (bgType === "jalan_gang_rt") {
      drawSkyGradient(ctx, P.morningTop, P.morningBot, X, Y, W, H);
      drawClouds(ctx, t, 230, "rgba(255,255,255,0.75)");
      ctx.fillStyle = "#fde68a";
      ctx.fillRect(X, 660, 420, 620);
      ctx.fillStyle = "#fca5a5";
      ctx.fillRect(720, 680, 560, 600);
      ctx.fillStyle = "#15803d";
      ctx.beginPath();
      ctx.arc(540, 740, 140, 0, Math.PI * 2);
      ctx.arc(650, 780, 110, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#334155";
      ctx.fillRect(X, 1240, W, H - 1240);
      ctx.fillStyle = "#facc15";
      for (let dx = X; dx < X + W; dx += 180) {
        ctx.fillRect(dx, 1490, 96, 18);
      }
      return;
    }

    if (bgType === "kolam_galatama" || bgType === "kolam_galatama_aksi") {
      if (bgType === "kolam_galatama_aksi") {
        drawSkyGradient(ctx, P.actionTop, P.actionBot, X, Y, W, H);
        ctx.save();
        ctx.translate(540, 960);
        ctx.strokeStyle = "rgba(255,255,255,0.28)";
        ctx.lineWidth = 10;
        for (let i = 0; i < 24; i++) {
          const ang = (i / 24) * Math.PI * 2 + t * 1.8;
          ctx.beginPath();
          ctx.moveTo(Math.cos(ang) * 280, Math.sin(ang) * 280);
          ctx.lineTo(Math.cos(ang) * 1250, Math.sin(ang) * 1250);
          ctx.stroke();
        }
        ctx.restore();
      } else {
        drawSkyGradient(ctx, P.pondTop, P.pondBot, X, Y, W, H);
        drawClouds(ctx, t, 210, "rgba(255,255,255,0.85)");
      }
      ctx.fillStyle = "#16a34a";
      ctx.fillRect(X, 790, W, 190);
      ctx.fillStyle = "#0284c7";
      ctx.beginPath();
      ctx.moveTo(X, 720);
      ctx.lineTo(540, 560);
      ctx.lineTo(X + W, 720);
      ctx.closePath();
      ctx.fill();
      ctx.fillStyle = "#f8fafc";
      ctx.font = "900 40px DejaVu Sans, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("KOLAM GALATAMA", 540, 685);

      ctx.fillStyle = bgType === "kolam_galatama_aksi" ? "#0369a1" : "#0ea5e9";
      ctx.fillRect(X, 940, W, 420);
      ctx.strokeStyle = "rgba(255,255,255,0.45)";
      ctx.lineWidth = 5;
      for (let r = 0; r < 6; r++) {
        const ry = 990 + r * 58;
        const rx = ((r * 210 + t * 48) % 1200) - 100;
        ctx.beginPath();
        ctx.moveTo(rx, ry);
        ctx.quadraticCurveTo(rx + 60, ry - 12, rx + 120, ry);
        ctx.stroke();
      }
      ctx.fillStyle = "#94a3b8";
      ctx.fillRect(X, 1320, W, H - 1320);
      ctx.fillStyle = "#64748b";
      ctx.fillRect(X, 1320, W, 28);
      return;
    }

    if (bgType === "kantor_rw") {
      drawSkyGradient(ctx, P.officeTop, P.officeBot, X, Y, W, H);
      ctx.fillStyle = "#78350f";
      ctx.fillRect(140, 420, 800, 420);
      ctx.fillStyle = "#fef3c7";
      ctx.fillRect(166, 446, 748, 368);
      ctx.fillStyle = "#0f172a";
      ctx.font = "900 42px DejaVu Sans, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("SEKRETARIAT RW 08", 540, 520);
      ctx.fillStyle = "#dc2626";
      ctx.fillRect(250, 565, 220, 175);
      ctx.fillStyle = "#38bdf8";
      ctx.fillRect(540, 575, 280, 165);
      ctx.fillStyle = "#d6c5a3";
      ctx.fillRect(X, 1310, W, H - 1310);
      ctx.strokeStyle = "#b5a07a";
      ctx.lineWidth = 4;
      for (let gx = X; gx < X + W; gx += 140) {
        ctx.beginPath();
        ctx.moveTo(gx, 1310);
        ctx.lineTo(gx, Y + H);
        ctx.stroke();
      }
      return;
    }

    drawSkyGradient(ctx, P.endingTop, P.endingBot, X, Y, W, H);
    ctx.strokeStyle = "rgba(251, 191, 36, 0.16)";
    ctx.lineWidth = 4;
    for (let i = 0; i < 12; i++) {
      const yy = 120 + i * 165;
      ctx.beginPath();
      ctx.moveTo(X, yy);
      ctx.lineTo(X + W, yy);
      ctx.stroke();
    }
  };
})();
