export interface RtoDecodeResult {
  normalized: string;
  isValidFormat: boolean;
  isBhSeries: boolean;
  stateName: string | null;
  rtoCode: string | null;
  rtoCity: string | null;
  label: string | null;
}

const STATE_NAMES: Record<string, string> = {
  AP: "Andhra Pradesh",
  AR: "Arunachal Pradesh",
  AS: "Assam",
  BR: "Bihar",
  CG: "Chhattisgarh",
  CH: "Chandigarh",
  DD: "Dadra & Nagar Haveli and Daman & Diu",
  DL: "Delhi",
  DN: "Dadra & Nagar Haveli",
  GA: "Goa",
  GJ: "Gujarat",
  HP: "Himachal Pradesh",
  HR: "Haryana",
  JH: "Jharkhand",
  JK: "Jammu & Kashmir",
  KA: "Karnataka",
  KL: "Kerala",
  LA: "Ladakh",
  LD: "Lakshadweep",
  MH: "Maharashtra",
  ML: "Meghalaya",
  MN: "Manipur",
  MP: "Madhya Pradesh",
  MZ: "Mizoram",
  NL: "Nagaland",
  OD: "Odisha",
  OR: "Odisha",
  PB: "Punjab",
  PY: "Puducherry",
  RJ: "Rajasthan",
  SK: "Sikkim",
  TN: "Tamil Nadu",
  TR: "Tripura",
  TS: "Telangana",
  UK: "Uttarakhand",
  UP: "Uttar Pradesh",
  WB: "West Bengal",
};

const RTO_CITIES: Record<string, string> = {
  // Himachal Pradesh
  HP01: "Shimla (Tourist)",
  HP02: "Shimla (Urban)",
  HP03: "Shimla",
  HP04: "Dharamshala",
  HP05: "Mandi",
  HP06: "Rampur",
  HP07: "Shimla",
  HP10: "Rohru",
  HP11: "Arki",
  HP12: "Nalagarh",
  HP14: "Solan",
  HP15: "Parwanoo",
  HP16: "Rajgarh",
  HP17: "Paonta Sahib",
  HP18: "Nahan",
  HP19: "Amb",
  HP20: "Una",
  HP21: "Barsar",
  HP22: "Hamirpur",
  HP23: "Ghumarwin",
  HP24: "Bilaspur",
  HP28: "Sarkaghat",
  HP29: "Jogindernagar",
  HP31: "Sundernagar",
  HP32: "Gohar",
  HP33: "Mandi",
  HP34: "Kullu",
  HP35: "Anni",
  HP36: "Dehra",
  HP37: "Palampur",
  HP38: "Nurpur",
  HP39: "Kangra (Dharamshala)",
  HP40: "Kangra",
  HP41: "Kaza",
  HP42: "Keylong",
  HP43: "Udaipur",
  HP44: "Churah",
  HP45: "Pangi",
  HP48: "Chamba",
  HP49: "Banjar",
  HP51: "Shimla (Rural)",
  HP52: "Shimla (Rural)",
  HP53: "Baijnath",
  HP54: "Jawali",
  HP55: "Nadaun",
  HP58: "Manali",
  HP62: "Dodra Kwar",
  HP63: "Shimla",
  HP64: "Solan",
  HP65: "Mandi",
  HP66: "Kullu",
  HP67: "Hamirpur",
  HP68: "Kangra",
  HP69: "Bilaspur",
  HP71: "Nahan",
  HP72: "Una",
  HP73: "Chamba",
  HP74: "Bhoranj",
  HP76: "Paddhar",
  HP77: "Dodra Kwar",
  HP78: "Bangana",
  HP79: "Sangrah",
  HP80: "Haroli",
  HP81: "Salooni",
  HP82: "Mandi (Balh)",
  HP83: "Jaisinghpur",
  HP84: "Sujanpur",
  HP85: "Shillai",
  HP86: "Dharampur",
  HP88: "Fatehpur",
  HP89: "Jhunduta",
  HP90: "Shahpur",
  HP92: "Rampur",
  HP93: "Baddi",
  HP94: "Nagrota Bagwan",
  HP95: "Kumarsain",
  HP96: "Dheera",
  HP97: "Indora",
  // Delhi
  DL01: "Delhi North (Mall Road)",
  DL02: "New Delhi (Tilak Marg)",
  DL03: "Delhi South (Sheikh Sarai)",
  DL04: "Delhi West (Janakpuri)",
  DL05: "Delhi North East (Loni Road)",
  DL06: "Delhi Central (Sarai Kale Khan)",
  DL07: "Delhi East (Mayur Vihar)",
  DL08: "Delhi North West (Wazirpur)",
  DL09: "Delhi South West (Dwarka)",
  DL10: "Delhi West (Raja Garden)",
  DL11: "Delhi North West (Rohini)",
  DL12: "Delhi South West (Vasant Vihar)",
  DL13: "Delhi East (Surajmal Vihar)",
  // Chandigarh & Punjab & Haryana
  CH01: "Chandigarh",
  CH02: "Chandigarh (Commercial)",
  CH03: "Chandigarh",
  CH04: "Chandigarh",
  PB01: "Chandigarh (Punjab Taxi)",
  PB02: "Amritsar",
  PB03: "Bathinda",
  PB07: "Hoshiarpur",
  PB08: "Jalandhar",
  PB10: "Ludhiana",
  PB11: "Patiala",
  PB65: "Mohali (SAS Nagar)",
  HR01: "Ambala",
  HR02: "Yamunanagar",
  HR03: "Panchkula",
  HR05: "Karnal",
  HR06: "Panipat",
  HR26: "Gurugram",
  HR51: "Faridabad",
  // Maharashtra, Karnataka, Tamil Nadu, UP, Gujarat, Rajasthan
  MH01: "Mumbai South (Tardeo)",
  MH02: "Mumbai West (Andheri)",
  MH03: "Mumbai East (Wadala)",
  MH04: "Thane",
  MH12: "Pune",
  MH14: "Pimpri-Chinchwad",
  KA01: "Bengaluru Central",
  KA02: "Bengaluru West",
  KA03: "Bengaluru East",
  KA04: "Bengaluru North",
  KA05: "Bengaluru South",
  TN01: "Chennai Central",
  TN07: "Chennai South",
  TN09: "Chennai West",
  UP14: "Ghaziabad",
  UP16: "Noida (Gautam Buddha Nagar)",
  UP32: "Lucknow",
  GJ01: "Ahmedabad",
  GJ05: "Surat",
  RJ14: "Jaipur",
  TS09: "Hyderabad Central",
  WB02: "Kolkata",
};

const STANDARD_PLATE_RE = /^[A-Z]{2}\d{1,2}[A-Z]{0,3}\d{1,4}$/;
const BH_PLATE_RE = /^\d{2}BH\d{4}[A-Z]{1,2}$/;

export function decodeIndianPlate(raw: string): RtoDecodeResult {
  const normalized = raw.toUpperCase().replace(/[^A-Z0-9]/g, "");
  if (!normalized) {
    return {
      normalized: "",
      isValidFormat: false,
      isBhSeries: false,
      stateName: null,
      rtoCode: null,
      rtoCity: null,
      label: null,
    };
  }

  if (BH_PLATE_RE.test(normalized)) {
    return {
      normalized,
      isValidFormat: true,
      isBhSeries: true,
      stateName: "Bharat Series (Pan-India)",
      rtoCode: "BH",
      rtoCity: "All-India BH Series",
      label: "Bharat Series (BH) · Pan-India Registration",
    };
  }

  const stateMatch = normalized.match(/^([A-Z]{2})(\d{1,2})?/);
  const stateCode = stateMatch?.[1] ?? null;
  const rtoNum = stateMatch?.[2] ? stateMatch[2].padStart(2, "0") : null;
  const stateName = stateCode ? (STATE_NAMES[stateCode] ?? null) : null;
  const rtoKey = stateCode && rtoNum ? `${stateCode}${rtoNum}` : null;
  const rtoCode = stateCode && rtoNum ? `${stateCode}-${rtoNum}` : stateCode;
  const rtoCity = rtoKey ? (RTO_CITIES[rtoKey] ?? null) : null;
  const isValidFormat = Boolean(stateName && STANDARD_PLATE_RE.test(normalized));

  let label: string | null = null;
  if (rtoCity && stateName) {
    label = `${rtoCity}, ${stateName} (${rtoCode})`;
  } else if (stateName && rtoCode) {
    label = `${stateName} (${rtoCode})`;
  } else if (stateName) {
    label = stateName;
  }

  return {
    normalized,
    isValidFormat,
    isBhSeries: false,
    stateName,
    rtoCode,
    rtoCity,
    label,
  };
}
