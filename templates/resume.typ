#let data = json(bytes(sys.inputs.data))
#let font-size = float(sys.inputs.at("font_size", default: "9.8")) * 1pt
#let margin-x = float(sys.inputs.at("margin_x", default: "0.43")) * 1in
#let margin-y = float(sys.inputs.at("margin_y", default: "0.39")) * 1in
#let item-gap = float(sys.inputs.at("item_gap", default: "3.2")) * 1pt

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
  leading: 0.48em,
)

#let section-header(title) = {
  v(item-gap + 1pt)
  text(weight: "bold", size: font-size + 0.7pt, tracking: 0.4pt, upper(title))
  v(-7pt)
  line(length: 100%, stroke: 0.7pt + rgb("#1f2937"))
  v(0pt)
}

// =============================================================================
// HEADER
// =============================================================================
#align(center)[
  #text(size: font-size + 7pt, weight: "bold")[#data.header.full_name]
  #v(-5pt)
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
// EXPERIENCE
// =============================================================================
#if data.experience.len() > 0 [
  #section-header("Experience")
  #for (idx, role) in data.experience.enumerate() [
    #grid(
      columns: (1fr, auto),
      align: (left, right),
      [*#role.role* — #role.company],
      [#emph[#role.date_range]],
    )
    #if role.url != "" [
      #let clean-url = role.url.replace("https://", "").replace("http://", "").trim("/")
      #let href = if role.url.starts-with("http") { role.url } else { "https://" + role.url }
      #text(size: font-size - 0.5pt)[#link(href)[#clean-url]]
    ]
    #set list(indent: 8pt, body-indent: 5pt, spacing: 2pt)
    #for bullet in role.bullets [
      - #bullet
    ]
    #if idx < data.experience.len() - 1 { v(item-gap) }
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
    #v(-4pt)
    #set list(indent: 8pt, body-indent: 5pt, spacing: 2pt)
    #for bullet in proj.bullets [
      - #bullet
    ]
    #if idx < data.projects.len() - 1 { v(item-gap) }
  ]
]

// =============================================================================
// CERTIFICATES & HACKATHONS
// =============================================================================
#if data.certificates.len() > 0 [
  #section-header("Certificates")
  #for certificate in data.certificates [
    #grid(
      columns: (1fr, auto),
      align: (left, right),
      [*#certificate.title*],
      [#emph[#certificate.date]],
    )
    #if certificate.url != "" [
      #let clean-url = certificate.url.replace("https://", "").replace("http://", "").trim("/")
      #let href = if certificate.url.starts-with("http") { certificate.url } else { "https://" + certificate.url }
      #text(size: font-size - 0.5pt)[#link(href)[#clean-url]]
    ]
    #set list(indent: 8pt, body-indent: 5pt, spacing: 2pt)
    #for bullet in certificate.bullets [
      - #bullet
    ]
  ]
]

#if data.hackathons.len() > 0 [
  #section-header("Hackathons")
  #for hackathon in data.hackathons [
    #grid(
      columns: (1fr, auto),
      align: (left, right),
      [*#hackathon.title*],
      [#emph[#hackathon.date]],
    )
    #if hackathon.url != "" [
      #let clean-url = hackathon.url.replace("https://", "").replace("http://", "").trim("/")
      #let href = if hackathon.url.starts-with("http") { hackathon.url } else { "https://" + hackathon.url }
      #text(size: font-size - 0.5pt)[#link(href)[#clean-url]]
    ]
    #set list(indent: 8pt, body-indent: 5pt, spacing: 2pt)
    #for bullet in hackathon.bullets [
      - #bullet
    ]
  ]
]

// =============================================================================
// ACHIEVEMENTS & COMPETITIVE PROGRAMMING
// =============================================================================
#if data.achievements_and_cp.len() > 0 [
  #section-header("Achievements & Competitive Programming")
  #set list(indent: 8pt, body-indent: 5pt, spacing: 2pt)
  #for item in data.achievements_and_cp [
    - #item
  ]
]