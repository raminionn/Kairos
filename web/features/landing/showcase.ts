// Before/after pairs for the "Real results" section on the landing page.
// Every pair is a real input and the output Kairos made from it. Files live in web/public/showcase/ (4:5).
export type ShowcasePair = {
  module: "Product Photos" | "Carousels" | "Video Clips";
  title: string;
  note: string;
  before: string;
  after: string;
};

export const SHOWCASE: ShowcasePair[] = [
  {
    module: "Product Photos",
    title: "Shirt on a hanger to catalogue shot",
    note: "A phone photo on a wall hanger. Kairos keeps the fabric, stripes and pocket exactly as they are and gives it a clean studio look.",
    before: "/showcase/shirt-front-before.webp",
    after: "/showcase/shirt-front-after.webp",
  },
  {
    module: "Product Photos",
    title: "Same shirt, back view",
    note: "The back of the same shirt, matched to the front so the listing looks like one set.",
    before: "/showcase/shirt-back-before.webp",
    after: "/showcase/shirt-back-after.webp",
  },
  {
    module: "Product Photos",
    title: "Serum bottle to summer ad",
    note: "A plain cut-out of the bottle becomes a fresh scene with leaf shadows and water drops. The label stays readable and untouched.",
    before: "/showcase/serum-before.webp",
    after: "/showcase/serum-after-1.webp",
  },
  {
    module: "Product Photos",
    title: "Same serum, new mood",
    note: "From the same photo, a calm marble look. Kairos makes several looks at once so you can pick one per campaign.",
    before: "/showcase/serum-before.webp",
    after: "/showcase/serum-after-2.webp",
  },
  {
    module: "Product Photos",
    title: "Candy pack to party scene",
    note: "A pack shot and a pile of sweets become one styled scene with props that match the flavour.",
    before: "/showcase/candy-before.webp",
    after: "/showcase/candy-after.webp",
  },
];

// Device mockups Kairos made from plain app and website screenshots.
export const MOCKUPS = [
  { title: "App mockup", note: "Three app screens placed on phones in a branded scene.", src: "/showcase/mockup-app.webp" },
  { title: "Website mockup", note: "A homepage screenshot placed on a laptop in a real setting.", src: "/showcase/mockup-web.webp" },
];
