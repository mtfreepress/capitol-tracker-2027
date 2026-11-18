import React from 'react';
import { css } from '@emotion/react';

export default function CalendarOverview({ dateData, committees, handleAnchorClick }) {
    const getCommitteeChamber = (committeeName, committeesData) => {
        // Guard against undefined/null
        if (typeof committeeName !== 'string') {
            return 'other';
        }
        
        const normalizedName = committeeName.toLowerCase().replace(/[,\.]/g, '').replace(/\s+/g, ' ').trim();
        const match = committeesData.find(d => {
            // Guard against committee objects without name property
            if (!d || typeof d.name !== 'string') return false;
            
            const normalizedCommitteeName = d.name.toLowerCase().replace(/[,\.]/g, '').replace(/\s+/g, ' ').trim();
            return normalizedCommitteeName === normalizedName;
        });
        
        // Safely access chamber
        return match?.chamber?.toLowerCase() || 'other';
    };
 return (
<div css={css`
    background-color: var(--gray1);
    padding: 0.75em;
    border-radius: 4px;
    margin-bottom: 1em;
    text-align: center;
    font-weight: 500;
`}>
    {dateData.hearings.length > 0 || dateData.floorDebates.length > 0 || dateData.finalVotes.length > 0 ? (
        <>
            <div css={css`
                display: flex;
                justify-content: space-around;
                flex-wrap: wrap;
                max-width: 900px;
                margin: 0 auto;
            `}>
                {/* HOUSE SECTION */}
                <div css={css`margin: 0.5em 1em;`}>
                    <div css={css`font-weight: bold; margin-bottom: 0.5em;`}>🏠 House</div>
                    <div css={css`
                        display: flex;
                        align-items: center;
                        font-size: 1em;
                    `}>
                        {/* Hearings */}
                        <div css={css`
                            display: flex;
                            flex-direction: column;
                            align-items: center;
                        `}>
                            <b css={css`color: #ce5a00; margin-bottom: 0.1em;`}> {/* Reduced margin */}
                                {dateData.hearings.filter(h => getCommitteeChamber(h.data.committee, committees) === 'house').length}
                            </b>
                            <a href="#house-hearings"
                                onClick={(e) => handleAnchorClick(e, 'house-hearings')}
                                css={css`
                                    text-decoration: none;
                                    &:hover { color: #ce5a00; }
                                `}>
                                Hearings
                            </a>
                        </div>
                        
                        {/* Bullet separator - centered */}
                        <span css={css`
                            margin: 0 0.8em;
                            color: #ce5a00;
                            align-self: center;
                            position: relative;
                            top: -0.1em; /* Slight adjustment to center with text */
                        `}>•</span>
                        
                        {/* Floor Debates */}
                        <div css={css`
                            display: flex;
                            flex-direction: column;
                            align-items: center;
                        `}>
                            <b css={css`color: #ce5a00; margin-bottom: 0.1em;`}> {/* Reduced margin */}
                                {dateData.floorDebates?.filter(debate => debate.data.billHolder?.toLowerCase() === "house").length || 0}
                            </b>
                            <a href="#house-debates"
                                onClick={(e) => handleAnchorClick(e, 'house-debates')}
                                css={css`
                                    text-decoration: none;
                                    display: flex;
                                    flex-direction: column;
                                    line-height: 0.85; /* Further tightened line spacing */
                                    text-align: center;
                                    &:hover { color: #ce5a00; }
                                `}>
                                <span>Floor</span>
                                <span>Debates</span>
                            </a>
                        </div>
                        
                        {/* Bullet separator - centered */}
                        <span css={css`
                            margin: 0 0.8em;
                            color: #ce5a00;
                            align-self: center;
                            position: relative;
                            top: -0.1em; /* Slight adjustment to center with text */
                        `}>•</span>
                        
                        {/* Floor Votes */}
                        <div css={css`
                            display: flex;
                            flex-direction: column;
                            align-items: center;
                        `}>
                            <b css={css`color: #ce5a00; margin-bottom: 0.1em;`}> {/* Reduced margin */}
                                {dateData.finalVotes?.filter(vote => vote.data.billHolder?.toLowerCase() === "house").length || 0}
                            </b>
                            <a href="#house-votes"
                                onClick={(e) => handleAnchorClick(e, 'house-votes')}
                                css={css`
                                    text-decoration: none;
                                    display: flex;
                                    flex-direction: column;
                                    line-height: 0.85; /* Further tightened line spacing */
                                    text-align: center;
                                    &:hover { color: #ce5a00; }
                                `}>
                                <span>Floor</span>
                                <span>Votes</span>
                            </a>
                        </div>
                    </div>
                </div>
                
                {/* SENATE SECTION - with the same spacing adjustments */}
                <div css={css`margin: 0.5em 1em;`}>
                    <div css={css`font-weight: bold; margin-bottom: 0.5em;`}>🏛 Senate</div>
                    <div css={css`
                        display: flex;
                        align-items: center;
                        font-size: 1em;
                    `}>
                        {/* Hearings */}
                        <div css={css`
                            display: flex;
                            flex-direction: column;
                            align-items: center;
                        `}>
                            <b css={css`color: #ce5a00; margin-bottom: 0.1em;`}> {/* Reduced margin */}
                                {dateData.hearings.filter(h => getCommitteeChamber(h.data.committee, committees) === 'senate').length}
                            </b>
                            <a href="#senate-hearings"
                                onClick={(e) => handleAnchorClick(e, 'senate-hearings')}
                                css={css`
                                    text-decoration: none;
                                    &:hover { color: #ce5a00; }
                                `}>
                                Hearings
                            </a>
                        </div>
                        
                        {/* Bullet separator - centered */}
                        <span css={css`
                            margin: 0 0.8em;
                            color: #ce5a00;
                            align-self: center;
                            position: relative;
                            top: -0.1em; /* Slight adjustment to center with text */
                        `}>•</span>
                        
                        {/* Floor Debates */}
                        <div css={css`
                            display: flex;
                            flex-direction: column;
                            align-items: center;
                        `}>
                            <b css={css`color: #ce5a00; margin-bottom: 0.04em;`}> {/* Reduced margin */}
                                {dateData.floorDebates?.filter(debate => debate.data.billHolder?.toLowerCase() === "senate").length || 0}
                            </b>
                            <a href="#senate-debates"
                                onClick={(e) => handleAnchorClick(e, 'senate-debates')}
                                css={css`
                                    text-decoration: none;
                                    display: flex;
                                    flex-direction: column;
                                    line-height: 0.85; /* Further tightened line spacing */
                                    text-align: center;
                                    &:hover { color: #ce5a00; }
                                `}>
                                <span>Floor</span>
                                <span>Debates</span>
                            </a>
                        </div>
                        
                        {/* Bullet separator - centered */}
                        <span css={css`
                            margin: 0 0.8em;
                            color: #ce5a00;
                            align-self: center;
                            position: relative;
                            top: -0.1em; /* Slight adjustment to center with text */
                        `}>•</span>
                        
                        {/* Floor Votes */}
                        <div css={css`
                            display: flex;
                            flex-direction: column;
                            align-items: center;
                        `}>
                            <b css={css`color: #ce5a00; margin-bottom: 0.04em;`}>
                                {dateData.finalVotes?.filter(vote => vote.data.billHolder?.toLowerCase() === "senate").length || 0}
                            </b>
                            <a href="#senate-votes"
                                onClick={(e) => handleAnchorClick(e, 'senate-votes')}
                                css={css`
                                    text-decoration: none;
                                    display: flex;
                                    flex-direction: column;
                                    line-height: 0.85; /* Further tightened line spacing */
                                    text-align: center;
                                    &:hover { color: #ce5a00; }
                                `}>
                                <span>Floor</span>
                                <span>Votes</span>
                            </a>
                        </div>
                    </div>
                </div>
            </div>
        </>
    ) : (
        <span>No scheduled legislative activity</span>
    )}
</div>

 );
}
