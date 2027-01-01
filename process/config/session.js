import { getJson } from '../utils.js'

const session = getJson('./config/session.json')
export const SESSION_END_DATE = session.sineDieDate
export const inputs = session.inputFiles
