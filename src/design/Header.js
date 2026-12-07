import { sessionYear, legislatureOrdinal, basePath } from '../config/session';
import React from "react";
import { css } from '@emotion/react';

import Link from '../components/InternalLink';

// import MTFPLogo from '../images/mtfp-logo.png';
import MTFPLogo from '../../public/mtfp-logo.png'
import { updateTime as formatUpdateTime } from '../lib/timestamps';
import { useShellData } from '../lib/shell-context';

import '../styles/base.css';


// import headerBackground from "../../public/cap-tracker-background.png";
import headerBackground from "../../public/cap-tracker-background.jpg";

const title = `${sessionYear} Capitol Tracker`;
const ordinalSuffix = legislatureOrdinal % 100 >= 11 && legislatureOrdinal % 100 <= 13 ? 'th'
    : ({ 1: 'st', 2: 'nd', 3: 'rd' }[legislatureOrdinal % 10] || 'th');
const subtitle = `The lawmakers, bills and votes of the ${legislatureOrdinal}${ordinalSuffix} Montana Legislature`;
const headerDonateLink = `https://montanafreepress.org/donate?utm_source=website&utm_medium=capitoltracker&utm_campaign=${sessionYear}-CapitolTracker-donate-header`;

const headerStyle = css`
  background-color: var(--tan7);
  background-image: linear-gradient(rgba(23, 24, 24, 0.2), rgba(23, 24, 24, 0.5)), url(${headerBackground.src});
  background-size: cover;
  background-position: center;
  margin-bottom: 10px;
  padding: 1em;
`;

const titleStyle = css`
  color: var(--tan4);
  font-size: 3em;
  margin-bottom: 5px;
  margin-top: 0;
  font-weight: normal;
  text-transform: uppercase;
  text-align: center;

  a {
    color: var(--gray1);
    text-decoration: none;
  }
  a:hover {
    color: var(--link);
    text-decoration: none;
  }

  @media screen and (max-width: 468px) {
    font-size: 2em;
  }
`;

const subtitleStyle = css`
  color: var(--tan4);
  font-size: 1.15em;
  text-align: center;
  margin-left: 5px;
  margin-right: 5px;
  margin-top: 5px;
`;

const mtfpBlurbCss = css`
  text-align: center;
  color: var(--gray1);
  font-style: italic;
`;

const updateCss = css`
  color: var(--tan4);
  font-size: 0.9em;
  margin-top: 1em;
  text-align: center;
`;

const Header = () => {
    const { header = {} } = useShellData();
    const { updateTime } = header;

    return (
        <div css={headerStyle}>
            <h1 css={titleStyle}>
                <Link href="/" prefetch={false}>{title}</Link>
            </h1>
            <h2 css={subtitleStyle}>{subtitle}</h2>
            <div css={mtfpBlurbCss}>
                A digital guide by <img src={MTFPLogo.src} alt="MTFP Logo" style={{ height: '1.5em', verticalAlign: 'middle' }} /> | <a href={headerDonateLink}>Support this work</a>
            </div>
            {updateTime && (
                <div css={updateCss}>
                    Last update: {formatUpdateTime(updateTime)}
                </div>
            )}
            {header.live && <div css={updateCss} hidden data-live-update-container>
                Last update: <time data-live-update-url={`${basePath}/data/current.json`} />
            </div>}
        </div>
    );
}

export default Header;
