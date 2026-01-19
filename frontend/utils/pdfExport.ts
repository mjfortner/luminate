import jsPDF from 'jspdf';
import autoTable from 'jspdf-autotable';
import { CourseData } from '@/types/course';

// Extend jsPDF with the autoTable plugin
interface jsPDFWithAutoTable extends jsPDF {
  autoTable: typeof autoTable;
}

// Type definition for the autoTable cell hook
interface CellHookData {
  table: any;
  row: any;
  column: any;
  cell: any;
  section: 'head' | 'body' | 'foot';
  settings: any;
  doc: jsPDF;
}

// Type definition for a Table of Contents entry
interface TocEntry {
    title: string;
    pageNumber: number;
    level: 'chapter' | 'lesson';
}

/**
 * =================================================================================
 * MODERN SCHOLAR PDF EXPORT (v3)
 * =================================================================================
 * This module refactors the PDF generation to use a centralized design system.
 * The goal is a clean, professional, and highly shareable document that users
 * are proud of, driving the application's virality loop.
 *
 * Key principles:
 * 1. Centralized Theme: All styling (colors, fonts, spacing) is managed in one
 * `theme` object for consistency and easy updates.
 * 2. Typographic Hierarchy: Clear and elegant hierarchy using a single font
 * family with varied weights and sizes.
 * 3. Whitespace as a Tool: Generous margins and spacing create a breathable,
 * uncluttered, and premium reading experience.
 * 4. Subtle Branding: The user's content is the hero. Branding is completely
 * removed to maximize the perceived value and ownership for the user.
 * =================================================================================
 */

// --- 1. THEME & DESIGN SYSTEM ---
const theme = {
  colors: {
    textPrimary: '#1a202c',   // Dark, almost black for high readability
    textSecondary: '#4a5568', // Muted gray for secondary info
    accent: '#2d3748',        // A strong, dark slate for accents and borders
    backgroundSubtle: '#f7fafc', // Very light gray for backgrounds
    border: '#e2e8f0',        // Light gray for subtle dividers
  },
  fonts: {
    // Using 'times' for a more classic, scholarly feel than the default 'helvetica'.
    family: 'times',
  },
  fontSizes: {
    xs: 8,
    sm: 9.5,
    base: 11,
    lg: 14,
    xl: 18,
    xxl: 26,
    xxxl: 36,
  },
  spacing: {
    xs: 4,
    sm: 8,
    md: 12,
    lg: 20,
    xl: 30,
    xxl: 40,
  },
  lineHeights: {
    body: 1.6,
    heading: 1.3,
  },
  page: {
    margin: 50,
  },
};

export const exportCourseToPDF = async (courseData: CourseData): Promise<void> => {
  const doc = new jsPDF() as jsPDFWithAutoTable;
  const pageWidth = doc.internal.pageSize.getWidth();
  const pageHeight = doc.internal.pageSize.getHeight();
  const contentWidth = pageWidth - 2 * theme.page.margin;
  let yPosition = theme.page.margin;
  
  const tocEntries: TocEntry[] = [];
  let currentChapterTitle = '';
  let currentLessonTitle = '';

  // --- 2. CORE LAYOUT & UTILITY FUNCTIONS ---

  const addNewPage = (isFirstPageOfSection = false) => {
    if (doc.getCurrentPageInfo().pageNumber !== 1) {
        addFooter();
    }
    doc.addPage();
    yPosition = theme.page.margin;
    addHeader();
    if (isFirstPageOfSection) {
      yPosition += theme.spacing.lg;
    }
  };

  const addNewPageIfNeeded = (requiredSpace: number) => {
    if (yPosition + requiredSpace > pageHeight - theme.page.margin) {
      addNewPage();
    }
  };

  const addHeader = () => {
    doc.setFont(theme.fonts.family, 'italic');
    doc.setFontSize(theme.fontSizes.xs);
    doc.setTextColor(theme.colors.textSecondary);

    const headerY = theme.spacing.xl;
    doc.text(currentChapterTitle, theme.page.margin, headerY);
    
    const lessonTextWidth = doc.getTextWidth(currentLessonTitle);
    doc.text(currentLessonTitle, pageWidth - theme.page.margin - lessonTextWidth, headerY);
    
    // Add a subtle line below the header
    doc.setDrawColor(theme.colors.border);
    doc.line(theme.page.margin, headerY + theme.spacing.xs, pageWidth - theme.page.margin, headerY + theme.spacing.xs);
  };

  const addFooter = () => {
    const pageNum = doc.getCurrentPageInfo().pageNumber.toString();
    doc.setFont(theme.fonts.family, 'normal');
    doc.setFontSize(theme.fontSizes.sm);
    doc.setTextColor(theme.colors.textSecondary);
    const textWidth = doc.getTextWidth(pageNum);
    doc.text(pageNum, (pageWidth - textWidth) / 2, pageHeight - theme.spacing.lg);
  };

  const addStyledText = (
    text: string,
    options: {
      fontSize?: number;
      fontStyle?: 'normal' | 'bold' | 'italic' | 'bolditalic';
      color?: string;
      align?: 'left' | 'center' | 'right';
      x?: number;
      y?: number;
      maxWidth?: number;
      lineHeightFactor?: number;
      marginBottom?: number;
      marginTop?: number;
    } = {}
  ) => {
    const {
      fontSize = theme.fontSizes.base,
      fontStyle = 'normal',
      color = theme.colors.textPrimary,
      align = 'left',
      x = theme.page.margin,
      y,
      maxWidth = contentWidth,
      lineHeightFactor = theme.lineHeights.body,
      marginBottom = theme.spacing.lg,
      marginTop = 0,
    } = options;

    yPosition += marginTop;
    addNewPageIfNeeded(fontSize * 2);

    doc.setFont(theme.fonts.family, fontStyle);
    doc.setFontSize(fontSize);
    doc.setTextColor(color);

    const lines = doc.splitTextToSize(text, maxWidth);
    const lineHeight = fontSize * lineHeightFactor;
    const textBlockHeight = lines.length * lineHeight;

    addNewPageIfNeeded(textBlockHeight + marginBottom);

    const finalY = y || yPosition;

    lines.forEach((line: string, index: number) => {
      let finalX = x;
      if (align === 'center') {
        const lineWidth = doc.getTextWidth(line);
        finalX = (pageWidth - lineWidth) / 2;
      } else if (align === 'right') {
        const lineWidth = doc.getTextWidth(line);
        finalX = pageWidth - theme.page.margin - lineWidth;
      }
      doc.text(line, finalX, finalY + (index * lineHeight));
    });

    if (y === undefined) {
      yPosition += textBlockHeight + marginBottom;
    }
  };

  // --- 3. PDF SECTION RENDERERS ---

  const renderTitlePage = () => {
    yPosition = pageHeight * 0.3;
    addStyledText(courseData.course_title, {
      fontSize: theme.fontSizes.xxxl,
      fontStyle: 'bold',
      align: 'center',
      lineHeightFactor: theme.lineHeights.heading,
      marginBottom: theme.spacing.md,
    });

    const totalLessons = courseData.sections.reduce((acc, section) => acc + section.subsections.length, 0);
    addStyledText(`${courseData.sections.length} Chapters • ${totalLessons} Lessons`, {
      fontSize: theme.fontSizes.lg,
      color: theme.colors.textSecondary,
      align: 'center',
      marginBottom: theme.spacing.xxl,
    });

    addStyledText(`Generated on ${new Date().toLocaleDateString('en-US', { year: 'numeric', month: 'long', day: 'numeric' })}`, {
      fontSize: theme.fontSizes.sm,
      color: theme.colors.textSecondary,
      align: 'center',
    });
  };

  const renderTableOfContents = (entries: TocEntry[]) => {
    currentChapterTitle = "Contents";
    currentLessonTitle = "";
    yPosition = theme.page.margin;
    addHeader();
    yPosition += theme.spacing.lg;

    addStyledText('Contents', {
      fontSize: theme.fontSizes.xxl,
      fontStyle: 'bold',
      marginBottom: theme.spacing.xxl,
    });

    const tocBody = entries.map(entry => {
        return [entry.title, entry.pageNumber.toString()];
    });

    autoTable(doc, {
      startY: yPosition,
      body: tocBody,
      theme: 'plain',
      styles: {
        font: theme.fonts.family,
        fontSize: theme.fontSizes.base,
        cellPadding: { top: 3, bottom: 3 },
      },
      columnStyles: {
        0: { cellWidth: contentWidth * 0.85, textColor: theme.colors.textPrimary },
        1: { cellWidth: contentWidth * 0.15, halign: 'right', textColor: theme.colors.textSecondary },
      },
      didParseCell: (data: CellHookData) => {
        if (data.section === 'body') {
          const entry = entries[data.row.index];
          if (entry) {
            if (entry.level === 'chapter') {
              data.cell.styles.fontStyle = 'bold';
              data.cell.styles.fontSize = theme.fontSizes.lg;
              data.cell.styles.textColor = theme.colors.accent;
            } else {
              // Indent lesson titles for visual hierarchy
              data.cell.text = '    ' + data.cell.text;
            }
          }
        }
      },
    });
    yPosition = (doc as any).lastAutoTable.finalY + theme.spacing.xl;
  };

  const renderCourseContent = () => {
    courseData.sections.forEach((section, sectionIdx) => {
      addNewPage(true);
      const chapterTitle = `Chapter ${sectionIdx + 1}: ${section.title}`;
      tocEntries.push({ title: chapterTitle, pageNumber: doc.getCurrentPageInfo().pageNumber, level: 'chapter' });
      
      currentChapterTitle = `Chapter ${sectionIdx + 1}`;
      currentLessonTitle = section.title;

      addStyledText(`Chapter ${sectionIdx + 1}`, {
        fontSize: theme.fontSizes.lg,
        color: theme.colors.textSecondary,
        marginBottom: theme.spacing.xs,
        fontStyle: 'italic'
      });

      addStyledText(section.title, {
        fontSize: theme.fontSizes.xxl,
        fontStyle: 'bold',
        marginBottom: theme.spacing.xl,
        lineHeightFactor: theme.lineHeights.heading,
      });

      if (section.section_goal) {
        const goalText = `Chapter Objective: ${section.section_goal}`;
        addStyledText(goalText, {
          fontSize: theme.fontSizes.base,
          color: theme.colors.textSecondary,
          fontStyle: 'italic',
          marginBottom: theme.spacing.xl,
        });
      }

      section.subsections.forEach((subsection, subIdx) => {
        addNewPage(true);
        const lessonTitle = `${sectionIdx + 1}.${subIdx + 1} ${subsection.title}`;
        tocEntries.push({ title: lessonTitle, pageNumber: doc.getCurrentPageInfo().pageNumber, level: 'lesson' });
        
        currentLessonTitle = subsection.title;

        addStyledText(`Lesson ${subsection.title}`, {
          fontSize: theme.fontSizes.xl,
          fontStyle: 'bold',
          color: theme.colors.accent,
          marginBottom: theme.spacing.xl,
          lineHeightFactor: theme.lineHeights.heading,
        });

        if (subsection.guidelines) {
          addStyledText('Learning Guidelines', {
            fontSize: theme.fontSizes.base,
            fontStyle: 'bold',
            color: theme.colors.textSecondary,
            marginBottom: theme.spacing.sm,
          });
          addStyledText(subsection.guidelines, {
            fontSize: theme.fontSizes.base,
            color: theme.colors.textSecondary,
            marginBottom: theme.spacing.xl,
          });
        }
        
        if (subsection.content) {
            const paragraphs = subsection.content.split('\n\n').filter(p => p.trim());
            paragraphs.forEach(paragraph => {
                addStyledText(paragraph.trim(), { marginBottom: theme.spacing.md });
            });
        }

        if (subsection.quiz && subsection.quiz.length > 0) {
            yPosition += theme.spacing.lg;
            addNewPageIfNeeded(100);
            doc.setDrawColor(theme.colors.border);
            doc.line(theme.page.margin, yPosition, pageWidth - theme.page.margin, yPosition);
            yPosition += theme.spacing.lg;

            addStyledText('Knowledge Check', {
                fontSize: theme.fontSizes.lg,
                fontStyle: 'bold',
                color: theme.colors.accent,
                marginBottom: theme.spacing.lg,
            });

            subsection.quiz.forEach((question, qIdx) => {
                addNewPageIfNeeded(80);
                addStyledText(`${qIdx + 1}. ${question.question}`, {
                    fontStyle: 'bold',
                    marginBottom: theme.spacing.md,
                });

                question.options.forEach((option, optIdx) => {
                    const label = String.fromCharCode(65 + optIdx);
                    addStyledText(`${label}. ${option}`, {
                        x: theme.page.margin + theme.spacing.md,
                        maxWidth: contentWidth - theme.spacing.md,
                        marginBottom: theme.spacing.sm,
                        fontSize: theme.fontSizes.sm
                    });
                });

                if (question.explanations[question.answer]) {
                    let explanation = question.explanations[question.answer].replace(/^(Correct\.?\s*|This is correct\.?\s*)/i, '').trim();
                    explanation = explanation.charAt(0).toUpperCase() + explanation.slice(1);
                    
                    yPosition += theme.spacing.sm;
                    const explanationLines = doc.splitTextToSize(explanation, contentWidth - theme.spacing.xl);
                    const rectHeight = (explanationLines.length * theme.fontSizes.sm * 1.2) + theme.spacing.md * 2;

                    addNewPageIfNeeded(rectHeight);

                    doc.setFillColor(theme.colors.backgroundSubtle);
                    doc.rect(theme.page.margin, yPosition, contentWidth, rectHeight, 'F');
                    
                    addStyledText(explanation, {
                        fontSize: theme.fontSizes.sm,
                        color: theme.colors.textSecondary,
                        x: theme.page.margin + theme.spacing.md,
                        y: yPosition + theme.spacing.md,
                        maxWidth: contentWidth - theme.spacing.md * 2,
                        lineHeightFactor: 1.2,
                    });
                    yPosition += rectHeight + theme.spacing.lg;
                }
            });
        }
      });
    });
  };

  // --- 4. PDF GENERATION EXECUTION ---

  renderTitlePage();
  renderCourseContent();
  
  // Create a new page for the TOC after the title page
  doc.insertPage(2);
  doc.setPage(2);
  renderTableOfContents(tocEntries);

  // Loop through all pages to add footers, ensuring the last page gets one
  const totalPages = doc.getNumberOfPages();
  for (let i = 1; i <= totalPages; i++) {
    doc.setPage(i);
    // Don't add a footer to the title page
    if (i > 1) {
      addFooter();
    }
  }

  const fileName = `${courseData.course_title.replace(/[^a-z0-9\s]/gi, '').replace(/\s+/g, '_').toLowerCase()}_textbook.pdf`;
  doc.save(fileName);
};
