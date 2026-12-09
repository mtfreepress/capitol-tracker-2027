import { getCorrespondingSenateDistrictNumber } from '../lib/utils';

// Official replacements documented by the Montana State Library:
// https://www.msl.mt.gov/geoinfo/GISWebServiceChanges
const GEOCODE_API_URL = 'https://gisservice.mt.gov/arcgis/rest/services/msdi_address_locator_geocode_v1/GeocodeServer/findAddressCandidates';
const HOUSE_DISTRICT_API_URL = 'https://gisservice.mt.gov/arcgis/rest/services/msdi_administrative_boundaries_map_v1/MapServer/63/query';

export default class DistrictMatcher {
    async matchAddressToLawmakers(address, callback, fallback) {
        const locations = await this.geocode(address);
        const location = this.pickAddress(locations);
        if (location) {
            const houseDistrict = await this.getDistrict(location.location, HOUSE_DISTRICT_API_URL);
            if (!houseDistrict) {
                fallback();
            } else {
                const hd = houseDistrict.features[0].attributes['District'];
                const sd = getCorrespondingSenateDistrictNumber(hd); // Directly calculate the senate district
                callback({
                    hd: `HD ${hd}`,
                    sd: `SD ${sd}`,
                    location: location.address,
                });
                
            }
        } else {
            fallback();
        }
    }

    async geocode(address) {
        const payload = {
            SingleLine: address,
            f: 'json',
            outSR: '102100'
        };
        const url = this.makeQuery(GEOCODE_API_URL, payload);
        return this.requestJson(url);
    }

    async getDistrict(coords, apiUrl) {
        const crs = '{"wkid":102100,"latestWkid":3857}';
        const payload = {
            f: 'json',
            where: '',
            returnGeometry: 'false',
            spatialRel: 'esriSpatialRelIntersects',
            geometry: `{"x":${coords.x},"y":${coords.y},"spatialReference":${crs}}`,
            geometryType: 'esriGeometryPoint',
            inSR: '102100',
            outFields: 'District',
            outSR: '102100',
        };
        const url = this.makeQuery(apiUrl, payload);
        const data = await this.requestJson(url);
        if (!Array.isArray(data.features) || !data.features.length || !data.features[0].attributes?.District) return null;
        return data;
    }

    async requestJson(url) {
        const response = await fetch(url);
        if (!response.ok) throw new Error('District service request failed');
        const data = await response.json();
        if (!data || typeof data !== 'object' || data.error) throw new Error('Invalid district service response');
        return data;
    }

    makeQuery = (url, params) => {
        let string = url + '?';
        for (let key in params) {
            string = string + `${encodeURIComponent(key)}=${encodeURIComponent(params[key])}&`;
        }
        return string.slice(0, -1);
    };

    pickAddress = (locations) => {
        if (!Array.isArray(locations?.candidates) || locations.candidates.length === 0) return null;
        return locations.candidates[0];
    };
}
