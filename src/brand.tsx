import React from 'react';
import './brand.css';

// 고려대학교 교육대학원 공식 누리집 머리글의 로고 원본을 그대로 쓴다(출처는 README).
export default function EduBrand() {
  return (
    <a
      className="ku-brand"
      href={window.location.href}
      aria-label="논문 사이트 새로고침"
      title="논문 사이트 새로고침"
      onClick={event => {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        window.location.reload();
      }}
    >
      <img src="./brand/korea-education-graduate-logo.svg" alt="고려대학교 교육대학원" width="287" height="71" />
    </a>
  );
}
