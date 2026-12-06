#let data = json(bytes(sys.inputs.data))
#let font-size = float(sys.inputs.at("font_size", default: "9.8")) * 1pt
#let margin-x = float(sys.inputs.at("margin_x", default: "0.45")) * 1in
#let margin-y = float(sys.inputs.at("margin_y", default: "0.42")) * 1in
#let item-gap = float(sys.inputs.at("item_gap", default: "4.5")) * 1pt

#set page(
  paper: "us-letter",
  margin: (x: margin-x, y: margin-y),
)

#set text(
  font: ("Liberation Sans", "DejaVu Sans", "Arial", "Helvetica"),
  size: font-size,
  fill: rgb("#111827"),
)

#set par(
  justify: false,
  leading: 0.52em,
)

#let section-header(title) = {
  v(item-gap + 2pt)
  text(weight: "bold", size: font-size + 0.7pt, tracking: 0.4pt, upper(title))
  v(-7pt)
  line(length: 100%, stroke: 0.7pt + rgb("#1f2937"))
  v(2pt)
}

// =============================================================================
// HEADER
// =============================================================================
#align(center)[
  #text(size: font-size + 7pt, weight: "bold")[#data.header.full_name]
  #v(-4pt)
  #let contact-parts = ()
  #if data.header.location != "" { contact-parts.push(data.header.location) }
  #if data.header.phone != "" { contact-parts.push(data.header.phone) }
  #if data.header.email != "" {
    contact-parts.push(link("mailto:" + data.header.email)[#data.header.email])
  }
  #for url in data.header.links {
    let clean-label = url.replace("https://", "").replace("http://", "").trim("/")
    let href = if url.starts-with("http") { url } else { "https://" + url }
    contact-parts.push(link(href)[#clean-label])
  }
  #text(size: font-size - 0.3pt)[#contact-parts.join("  |  ")]
]

// =============================================================================
// SUMMARY
// =============================================================================
#if data.summary != "" [
  #section-header("Summary")
  #data.summary
]

// =============================================================================
// EDUCATION
// =============================================================================
#section-header("Education")
#grid(
  columns: (1fr, auto),
  align: (left, right),
  [*#data.education.institution* \ #emph[#data.education.degree]],
  [*#data.education.graduation_date* \ #data.education.details],
)

// =============================================================================
// TECHNICAL SKILLS
// =============================================================================
#if data.skills.len() > 0 [
  #section-header("Technical Skills")
  #for group in data.skills [
    *#group.category:* #group.items.join(", ") \
  ]
]

// =============================================================================
// PROJECTS
// =============================================================================
#if data.projects.len() > 0 [
  #section-header("Projects")
  #for (idx, proj) in data.projects.enumerate() [
    #grid(
      columns: (1fr, auto),
      align: (left, right),
      [
        *#proj.name*
        #if proj.url != "" [
          #let clean-url = proj.url.replace("https://", "").replace("http://", "").trim("/")
          #let href = if proj.url.starts-with("http") { proj.url } else { "https://" + proj.url }
          — #link(href)[#text(size: font-size - 0.5pt)[#clean-url]]
        ]
      ],
      [#emph[#proj.tech_stack.join(", ")]],
    )
    #v(-3pt)
    #set list(indent: 8pt, body-indent: 5pt, spacing: 2.5pt)
    #for bullet in proj.bullets [
      - #bullet
    ]
    #if idx < data.projects.len() - 1 { v(item-gap) }
  ]
]

// =============================================================================
// ACHIEVEMENTS & COMPETITIVE PROGRAMMING
// =============================================================================
#if data.achievements_and_cp.len() > 0 [
  #section-header("Achievements & Competitive Programming")
  #set list(indent: 8pt, body-indent: 5pt, spacing: 2.5pt)
  #for item in data.achievements_and_cp [
    - #item
  ]
]