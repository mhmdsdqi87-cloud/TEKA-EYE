import QRCode from "qrcode";

export const dynamic = "force-dynamic";

// Renders the pairing payload as an SVG QR code, styled for the dark UI.
// The QR encodes service identity + one-time code only — never tokens.

const CODE_PATTERN = /^TEKA-[A-Z2-9]{4}-[A-Z2-9]{4}$/;

export async function GET(req: Request) {
  const code = new URL(req.url).searchParams.get("code") ?? "";
  if (!CODE_PATTERN.test(code)) {
    return new Response("Invalid pairing code", { status: 400 });
  }

  const payload = JSON.stringify({
    service: "TEKA_EYE",
    version: 1,
    pairingCode: code,
  });

  const svg = await QRCode.toString(payload, {
    type: "svg",
    margin: 1,
    width: 240,
    errorCorrectionLevel: "M",
    color: { dark: "#0B0B0B", light: "#F3F3F3" },
  });

  return new Response(svg, {
    headers: {
      "Content-Type": "image/svg+xml",
      "Cache-Control": "no-store",
    },
  });
}
