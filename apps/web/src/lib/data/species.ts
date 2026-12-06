/** English names for eBird species codes that show up in `top` lists. Unknown codes show as-is. */
const NAMES: Record<string, string> = {
	amufal1: 'Amur Falcon',
	barhea: 'Bar-headed Goose',
	blhgul1: 'Brown-headed Gull',
	blkkit3: 'Black Kite',
	blwsti1: 'Black-winged Stilt',
	comcra: 'Common Crane',
	comgre: 'Common Greenshank',
	comsan: 'Common Sandpiper',
	comtea: 'Green-winged Teal',
	demcra: 'Demoiselle Crane',
	eurwig: 'Eurasian Wigeon',
	gargan: 'Garganey',
	grefla2: 'Greater Flamingo',
	gresan1: 'Green Sandpiper',
	gryhea: 'Grey Heron',
	lessan1: 'Lesser Sand-Plover',
	litsti: 'Little Stint',
	norpin: 'Northern Pintail',
	norsho: 'Northern Shoveler',
	ruff: 'Ruff',
	rosste: 'Rosy Starling',
	woosan: 'Wood Sandpiper'
};

export function speciesName(code: string): string {
	return NAMES[code] ?? code;
}
