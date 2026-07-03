from __future__ import annotations

from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "project" / "assets"


def write(name: str, text: str) -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    (ASSETS / name).write_text(text.strip() + "\n", encoding="utf-8")


def main() -> None:
    write(
        "paper_texture.svg",
        """
<svg xmlns="http://www.w3.org/2000/svg" width="360" height="360" viewBox="0 0 360 360">
  <rect width="360" height="360" fill="#f2efe4"/>
  <filter id="n"><feTurbulence type="fractalNoise" baseFrequency="0.92" numOctaves="3" seed="14"/><feColorMatrix type="saturate" values="0"/><feComponentTransfer><feFuncA type="table" tableValues="0 0.12"/></feComponentTransfer></filter>
  <rect width="360" height="360" filter="url(#n)"/>
  <path d="M0 84H360M0 218H360M93 0V360M246 0V360" stroke="#171714" stroke-opacity="0.035"/>
</svg>
""",
    )
    write(
        "wood_texture.svg",
        """
<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" viewBox="0 0 1920 1080">
  <rect width="1920" height="1080" fill="#39251b"/>
  <filter id="grain"><feTurbulence baseFrequency="0.025 0.18" numOctaves="4" seed="9"/><feColorMatrix type="matrix" values="0.8 0.2 0 0 0 0.3 0.35 0.1 0 0 0.2 0.15 0.12 0 0 0 0 0 0.26 0"/></filter>
  <rect width="1920" height="1080" filter="url(#grain)" opacity="0.9"/>
  <g stroke="#8a6247" stroke-opacity="0.22" fill="none">
    <path d="M0 92C220 62 330 132 520 94S865 78 1040 112s368 36 880-14"/>
    <path d="M0 238C260 206 370 276 570 240s392-56 610-8 412 52 740-4"/>
    <path d="M0 461C240 416 420 500 610 464s348-68 560-22 438 78 750 6"/>
    <path d="M0 716C280 656 400 778 640 718s372-76 592-20 380 64 688-10"/>
    <path d="M0 934C300 892 420 980 658 932s352-58 562-18 400 56 700-2"/>
  </g>
</svg>
""",
    )
    write(
        "gavel.svg",
        """
<svg xmlns="http://www.w3.org/2000/svg" width="160" height="160" viewBox="0 0 160 160">
  <circle cx="80" cy="80" r="72" fill="#f7f1de" stroke="#171714" stroke-width="4" stroke-dasharray="10 8"/>
  <g fill="#171714" transform="rotate(-28 80 80)">
    <rect x="48" y="42" width="56" height="22" rx="4"/>
    <rect x="41" y="34" width="16" height="38" rx="3"/>
    <rect x="96" y="34" width="16" height="38" rx="3"/>
    <rect x="73" y="61" width="14" height="72" rx="5"/>
    <rect x="56" y="124" width="54" height="10" rx="3"/>
  </g>
</svg>
""",
    )
    write(
        "sample_document.svg",
        """
<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="740" viewBox="0 0 1000 740">
  <rect width="1000" height="740" fill="#fffaf0"/>
  <rect x="42" y="34" width="916" height="672" fill="none" stroke="#171714" stroke-opacity="0.22" stroke-width="3"/>
  <text x="80" y="96" font-family="Georgia,serif" font-size="54" font-weight="700" fill="#171714">A CASE ABOUT MEMORY CHIPS</text>
  <text x="82" y="137" font-family="Arial,sans-serif" font-size="22" fill="#5e5b52">UNITED STATES DISTRICT COURT · JUNE 30, 2026</text>
  <line x1="80" y1="164" x2="912" y2="164" stroke="#171714" stroke-opacity="0.35" stroke-width="3"/>
  <g font-family="Georgia,serif" font-size="25" fill="#171714">
    <text x="82" y="218">The complaint alleges that several memory-chip suppliers coordinated price</text>
    <text x="82" y="254">signals during periods of constrained supply. Internal communications and</text>
    <text x="82" y="290">public inventory guidance are cited as evidence in the filing.</text>
    <text x="82" y="356" font-weight="700">Count I: Restraint of Trade</text>
    <text x="82" y="406">Plaintiffs claim the companies exchanged forward-looking capacity plans.</text>
    <text x="82" y="442">The alleged result was a tighter market for DRAM and NAND components.</text>
    <text x="82" y="496">Manufacturers need huge amounts of memory, and small coordinated moves</text>
    <text x="82" y="532">can change the final price paid by device makers and consumers.</text>
    <text x="82" y="596">The defendants deny wrongdoing and say pricing reflected global demand.</text>
    <text x="82" y="632">A hearing is scheduled to determine whether discovery may proceed.</text>
  </g>
  <rect x="70" y="472" width="690" height="82" fill="#f2d84b" opacity="0.18"/>
  <text x="788" y="688" font-family="Arial,sans-serif" font-size="18" fill="#5e5b52">SOURCE: DEMO COURT FILING</text>
</svg>
""",
    )
    write(
        "evidence_note.svg",
        """
<svg xmlns="http://www.w3.org/2000/svg" width="360" height="150" viewBox="0 0 360 150">
  <rect width="360" height="150" fill="#f7f1de"/>
  <path d="M22 36H330M22 72H306M22 108H250" stroke="#171714" stroke-opacity="0.42" stroke-width="5"/>
  <text x="22" y="128" font-family="Arial,sans-serif" font-size="18" font-weight="700" fill="#42b88b">DISCOVERY NOTE</text>
</svg>
""",
    )
    subjects = [
        ("subject_1.svg", "#cde9dd", "MICRON", "MEMORY", "IDAHO"),
        ("subject_2.svg", "#f2d84b", "SAMSUNG", "FOUNDRY", "SEOUL"),
        ("subject_3.svg", "#e79a63", "SK HYNIX", "DRAM", "ICHEON"),
    ]
    for name, color, title, subtitle, location in subjects:
        write(
            name,
            f"""
<svg xmlns="http://www.w3.org/2000/svg" width="520" height="390" viewBox="0 0 520 390">
  <rect width="520" height="390" fill="#fbf7ea"/>
  <rect x="28" y="28" width="464" height="250" fill="{color}" opacity="0.74"/>
  <g fill="#171714">
    <rect x="94" y="96" width="332" height="126" rx="18"/>
    <rect x="132" y="124" width="38" height="70" fill="#fbf7ea"/>
    <rect x="194" y="124" width="38" height="70" fill="#fbf7ea"/>
    <rect x="256" y="124" width="38" height="70" fill="#fbf7ea"/>
    <rect x="318" y="124" width="38" height="70" fill="#fbf7ea"/>
    <path d="M80 116H42M80 152H42M80 188H42M440 116H478M440 152H478M440 188H478" stroke="#171714" stroke-width="12"/>
  </g>
  <path d="M34 326H302" stroke="#42b88b" stroke-width="7"/>
  <path d="M34 350H210" stroke="#171714" stroke-opacity="0.24" stroke-width="4"/>
</svg>
""",
        )
    write(
        "archival_photo.svg",
        """
<svg xmlns="http://www.w3.org/2000/svg" width="440" height="250" viewBox="0 0 440 250">
  <rect width="440" height="250" fill="#d2c6a9"/>
  <filter id="n"><feTurbulence baseFrequency="0.08" numOctaves="3" seed="4"/><feColorMatrix type="saturate" values="0"/></filter>
  <rect width="440" height="250" filter="url(#n)" opacity="0.25"/>
  <g fill="#171714" opacity="0.62">
    <rect x="36" y="136" width="368" height="58"/>
    <rect x="68" y="74" width="48" height="62"/>
    <rect x="142" y="52" width="48" height="84"/>
    <rect x="216" y="88" width="48" height="48"/>
    <rect x="290" y="60" width="48" height="76"/>
  </g>
  <text x="24" y="226" font-family="Arial,sans-serif" font-size="18" fill="#171714">ARCHIVAL FACTORY PHOTO · DEMO</text>
</svg>
""",
    )


if __name__ == "__main__":
    main()
