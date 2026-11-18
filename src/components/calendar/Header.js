import React, { useEffect, useRef, useState } from 'react';
import { css } from '@emotion/react';

export default function CalendarHeader({ day }) {
    const [isSticky, setIsSticky] = useState(false);
    const [navHeight, setNavHeight] = useState(88);
    const headerRef = useRef(null);
    const observerRef = useRef(null);

    useEffect(() => {
        
        // calculate nav height for position of "sticky" header
        function updateNavHeight() {
            const navElement = document.querySelector('nav') ||
                document.querySelector('header nav') ||
                document.querySelector('[css*="navCss"]');

            if (navElement) {
                const isMobile = window.innerWidth <= 440;
                const navRect = navElement.getBoundingClientRect();

                const mobileHeight = navRect.height + 20;
                const desktopHeight = navRect.height + 5;

                setNavHeight(isMobile ? mobileHeight : desktopHeight);

                document.documentElement.style.setProperty('--nav-height-mobile', `${mobileHeight}px`);
                document.documentElement.style.setProperty('--nav-height-desktop', `${desktopHeight}px`);

                console.log('Nav measurements:', {
                    isMobile,
                    height: navRect.height,
                    mobileHeight,
                    desktopHeight
                });
            }
        }

        observerRef.current = new IntersectionObserver(
            ([entry]) => {
                setIsSticky(!entry.isIntersecting);
            },
            {
                rootMargin: `-${navHeight}px 0px 0px 0px`,
                threshold: 0
            }
        );

        if (headerRef.current) {
            observerRef.current.observe(headerRef.current);
        }

        updateNavHeight();
        window.addEventListener('resize', updateNavHeight);

        return () => {
            if (observerRef.current) {
                observerRef.current.disconnect();
            }
            window.removeEventListener('resize', updateNavHeight);
        };
    }, [navHeight]);

    const initialHeaderStyle = css``;

    const headerStyle = css`
        display: flex;
        justify-content: center;
        
        h1 {
            color: white;
            background-color: var(--gray5);
            padding: 0.5em 0.5em;
            padding-right: 120px;
            border-radius: 4px;
            margin: 0 0 0.5em 0;
            display: flex;
            align-items: center;
            width: 100%;
            max-width: 768px;
            position: relative;
            
            &::before {
                content: "📅";
                margin-right: 0.5em;
            }
            
            .back-to-top {
                position: absolute;
                right: 10px;
                top: 50%;
                transform: translateY(-50%);
                background-color: transparent;
                color: var(--link);
                border: none;
                padding: 0.3em 0.8em;
                cursor: pointer;
                font-size: 0.8em;
                font-weight: normal;
                text-transform: none;
                letter-spacing: normal;
                
                /* Desktop-specific smaller size */
                @media (min-width: 768px) {
                    font-size: 0.7em;
                    padding: 0.25em 0.7em;
                }
                
               &:hover {
                    background-color: transparent;
                    text-decoration: underline;
                    color: var(--link);
                    border: none;
                }
            }
        }
    `;
    

    const stickyStyle = css`
        position: fixed;
        top: var(--nav-height-desktop, ${navHeight + 20}px);
        left: 0;
        right: 0;
        z-index: 1000;
        padding: 0;
        width: 100%;

        display: flex;
        justify-content: center;

        max-width: 800px;
        margin-left: auto;
        margin-right: auto;

        h1 {
            margin: 0;
            box-shadow: 0 2px 5px rgba(0,0,0,0.2);
            width: 100%;
            max-width: 768px;
        }

        @media (max-width: 440px) {
            top: var(--nav-height-mobile, ${navHeight + 65}px); 
            width: 97%
        }
    `;
    const scrollToTop = () => {
        window.scrollTo({
            top: 0,
            behavior: 'smooth'
        });
    };

    return <>
            <div
                ref={headerRef}
                id="header-observer"
                css={css`height: 1px; margin-bottom: -1px;`}
            />



            <div css={[headerStyle, isSticky && stickyStyle]}>
                {isSticky ? (
                    <h1>
                        {day}
                        <button
                            className="back-to-top"
                            onClick={scrollToTop}
                            aria-label="Back to top"
                        >
                            Back to top
                        </button>
                    </h1>
                ) : (
                    <h1>{day}</h1>
                )}
            </div>

            {isSticky && (
                <div css={css`
                    height: 60px;
                    margin-bottom: 0.5em;
                    
                    @media (max-width: 768px) {
                        height: 70px;
                    }
                `}></div>
            )}

    </>;
}
