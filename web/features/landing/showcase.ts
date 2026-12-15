// Before/after pairs for the "Real results" section on the landing page.
// Every pair is a real input and the output Kairos made from it. Files live in web/public/showcase/.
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
    title: "Phone photo to studio shot",
    note: "One plain photo in. Kairos keeps the product exactly as it is and builds the scene around it.",
    before: "/mock/product/source.jpg",
    after: "/mock/product/v1.jpg",
  },
  {
    module: "Product Photos",
    title: "Same product, new mood",
    note: "Three looks are made at the same time, so you can pick the one that fits the ad.",
    before: "/mock/product/source.jpg",
    after: "/mock/product/v2.jpg",
  },
];
