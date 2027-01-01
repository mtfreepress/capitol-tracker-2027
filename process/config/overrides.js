import { getJson } from '../utils.js'
import { inputs } from './session.js'

export const MANUAL_SIGNINGS = getJson(inputs.manualSignings)
export const MANUAL_VETOS = getJson(inputs.manualVetos)
export const LAWMAKER_REPLACEMENTS = getJson(inputs.lawmakerReplacements)
