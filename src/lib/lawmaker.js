import { compactBillTableRow, getLawmaker, getLawmakers } from './server-data';


export const getAllLawmakerKeys = () => {
    return getLawmakers().map(lawmaker => lawmaker.key);
};

export const fetchLawmakerData = (key) => {
    const lawmaker = getLawmaker(key);

    // If no lawmaker found, return null or handle error
    if (!lawmaker) {
        throw new Error(`Lawmaker with key ${key} not found`);
    }

    return {
        key: lawmaker.key,
        title: lawmaker.title,
        name: lawmaker.name,
        lastName: lawmaker.lastName,
        party: lawmaker.party,
        chamber: lawmaker.chamber,
        district: lawmaker.district,
        districtElexHistory: lawmaker.districtElexHistory,
        locale: lawmaker.locale,
        committees: lawmaker.committees,
        legislativeHistory: lawmaker.legislativeHistory,
        keyBillVotes: lawmaker.keyBillVotes || [],
        leadershipTitle: lawmaker.leadershipTitle || null,
        votingSummary: lawmaker.votingSummary,
        sponsoredBills: (lawmaker.sponsoredBills || []).map(compactBillTableRow),
        phone: lawmaker.phone || null,
        email: lawmaker.email || null,
        articles: lawmaker.articles || [],
        districtLocale: lawmaker.districtLocale || '', // not sure if this is used
        lawmakerPageText: lawmaker.lawmakerPageText || null,
        portrait: lawmaker.imageSlug,
    };
};

export const fetchLawmakerPaths = () => {
    return getLawmakers().map((lawmaker) => ({
        params: { key: lawmaker.key },
    }));
};
