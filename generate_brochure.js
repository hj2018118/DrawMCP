const { Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell,
        Header, Footer, AlignmentType, LevelFormat,
        HeadingLevel, BorderStyle, WidthType, ShadingType,
        PageNumber, PageBreak } = require('docx');
const fs = require('fs');

// 边框样式
const border = { style: BorderStyle.SINGLE, size: 1, color: "CCCCCC" };
const borders = { top: border, bottom: border, left: border, right: border };

// 单元格内边距
const cellMargins = { top: 80, bottom: 80, left: 120, right: 120 };

// 创建标题单元格
function createHeaderCell(text, width) {
  return new TableCell({
    borders,
    width: { size: width, type: WidthType.DXA },
    shading: { fill: "1E88E5", type: ShadingType.CLEAR },
    margins: cellMargins,
    verticalAlign: "center",
    children: [new Paragraph({
      alignment: AlignmentType.CENTER,
      children: [new TextRun({ text: text, bold: true, color: "FFFFFF", font: { eastAsia: "Microsoft YaHei" } })]
    })]
  });
}

// 创建内容单元格
function createCell(text, width, align = AlignmentType.LEFT) {
  return new TableCell({
    borders,
    width: { size: width, type: WidthType.DXA },
    margins: cellMargins,
    children: [new Paragraph({
      alignment: align,
      children: [new TextRun({ text: text, font: { eastAsia: "Microsoft YaHei" }, size: 20 })]
    })]
  });
}

const doc = new Document({
  styles: {
    default: {
      document: {
        run: {
          font: {
            ascii: "Arial",
            hAnsi: "Arial",
            eastAsia: "Microsoft YaHei"
          },
          size: 22
        }
      }
    },
    paragraphStyles: [
      {
        id: "Heading1",
        name: "Heading 1",
        basedOn: "Normal",
        next: "Normal",
        quickFormat: true,
        run: {
          size: 36,
          bold: true,
          color: "1565C0",
          font: { ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft YaHei" }
        },
        paragraph: { spacing: { before: 360, after: 240 }, outlineLevel: 0, keepNext: false, keepLines: false }
      },
      {
        id: "Heading2",
        name: "Heading 2",
        basedOn: "Normal",
        next: "Normal",
        quickFormat: true,
        run: {
          size: 28,
          bold: true,
          color: "1976D2",
          font: { ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft YaHei" }
        },
        paragraph: { spacing: { before: 280, after: 180 }, outlineLevel: 1, keepNext: false, keepLines: false }
      },
      {
        id: "Heading3",
        name: "Heading 3",
        basedOn: "Normal",
        next: "Normal",
        quickFormat: true,
        run: {
          size: 24,
          bold: true,
          color: "2196F3",
          font: { ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft YaHei" }
        },
        paragraph: { spacing: { before: 200, after: 140 }, outlineLevel: 2, keepNext: false, keepLines: false }
      },
    ]
  },
  numbering: {
    config: [
      {
        reference: "bullets",
        levels: [{
          level: 0,
          format: LevelFormat.BULLET,
          text: "•",
          alignment: AlignmentType.LEFT,
          style: { paragraph: { indent: { left: 720, hanging: 360 } } }
        }]
      },
      {
        reference: "numbers",
        levels: [{
          level: 0,
          format: LevelFormat.DECIMAL,
          text: "%1.",
          alignment: AlignmentType.LEFT,
          style: { paragraph: { indent: { left: 720, hanging: 360 } } }
        }]
      },
    ]
  },
  sections: [{
    properties: {
      page: {
        size: {
          width: 11906,
          height: 16838
        },
        margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 }
      }
    },
    headers: {
      default: new Header({
        children: [new Paragraph({
          alignment: AlignmentType.RIGHT,
          children: [new TextRun({ text: "CAD_MCP 产品宣传书", color: "999999", size: 18, font: { eastAsia: "Microsoft YaHei" } })]
        })]
      })
    },
    footers: {
      default: new Footer({
        children: [new Paragraph({
          alignment: AlignmentType.CENTER,
          children: [
            new TextRun({ text: "第 ", color: "999999", size: 18, font: { eastAsia: "Microsoft YaHei" } }),
            new TextRun({ children: [PageNumber.CURRENT], color: "999999", size: 18 }),
            new TextRun({ text: " 页", color: "999999", size: 18, font: { eastAsia: "Microsoft YaHei" } })
          ]
        })]
      })
    },
    children: [
      // ==================== 封面 ====================
      new Paragraph({ spacing: { before: 2400 } }),
      new Paragraph({
        alignment: AlignmentType.CENTER,
        spacing: { after: 200 },
        children: [new TextRun({
          text: "CAD_MCP",
          bold: true,
          size: 72,
          color: "1565C0",
          font: { ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft YaHei" }
        })]
      }),
      new Paragraph({
        alignment: AlignmentType.CENTER,
        spacing: { after: 400 },
        children: [new TextRun({
          text: "AI 驱动的 CAD 智能自动化平台",
          bold: true,
          size: 40,
          color: "1976D2",
          font: { ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft YaHei" }
        })]
      }),
      new Paragraph({
        alignment: AlignmentType.CENTER,
        spacing: { after: 600 },
        children: [new TextRun({
          text: "用自然语言对话，释放 CAD 设计生产力",
          size: 26,
          color: "424242",
          font: { ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft YaHei" }
        })]
      }),
      new Paragraph({ spacing: { before: 1200 } }),
      new Paragraph({
        alignment: AlignmentType.CENTER,
        children: [new TextRun({
          text: "产品宣传书 & 功能开发计划",
          size: 28,
          color: "616161",
          font: { ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft YaHei" }
        })]
      }),
      new Paragraph({
        alignment: AlignmentType.CENTER,
        spacing: { before: 200 },
        children: [new TextRun({
          text: "版本 1.0",
          size: 22,
          color: "9E9E9E",
          font: { ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft YaHei" }
        })]
      }),
      new Paragraph({
        alignment: AlignmentType.CENTER,
        spacing: { before: 100 },
        children: [new TextRun({
          text: "2026 年 9 月",
          size: 22,
          color: "9E9E9E",
          font: { ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft YaHei" }
        })]
      }),

      // ==================== 分页 ====================
      new Paragraph({ children: [new PageBreak()] }),

      // ==================== 目录 ====================
      new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun("目录")] }),
      new Paragraph({ numbering: { reference: "numbers", level: 0 }, spacing: { after: 80 },
        children: [new TextRun("产品概述")] }),
      new Paragraph({ numbering: { reference: "numbers", level: 0 }, spacing: { after: 80 },
        children: [new TextRun("产品亮点")] }),
      new Paragraph({ numbering: { reference: "numbers", level: 0 }, spacing: { after: 80 },
        children: [new TextRun("核心架构")] }),
      new Paragraph({ numbering: { reference: "numbers", level: 0 }, spacing: { after: 80 },
        children: [new TextRun("核心功能模块")] }),
      new Paragraph({ numbering: { reference: "numbers", level: 0 }, spacing: { after: 80 },
        children: [new TextRun("技术优势")] }),
      new Paragraph({ numbering: { reference: "numbers", level: 0 }, spacing: { after: 80 },
        children: [new TextRun("应用场景")] }),
      new Paragraph({ numbering: { reference: "numbers", level: 0 }, spacing: { after: 80 },
        children: [new TextRun("功能开发计划")] }),
      new Paragraph({ numbering: { reference: "numbers", level: 0 }, spacing: { after: 80 },
        children: [new TextRun("产品价值")] }),

      // ==================== 分页 ====================
      new Paragraph({ children: [new PageBreak()] }),

      // ==================== 1. 产品概述 ====================
      new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun("一、产品概述")] }),
      new Paragraph({
        spacing: { after: 200, line: 360 },
        children: [new TextRun({
          text: "CAD_MCP 是一款基于大语言模型（LLM）的智能 CAD 自动化平台，通过自然语言对话的方式实现 CAD 软件的智能操作。产品采用 MCP（Model Context Protocol）协议架构，将 AI 大模型的理解能力与 CAD 软件的专业绘图能力深度融合，让设计师只需用自然语言描述需求，即可完成复杂的绘图、编辑、查询和导出操作。",
          font: { eastAsia: "Microsoft YaHei" }
        })]
      }),
      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("1.1 产品定位")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("面向建筑、机械、电气等 CAD 设计领域的智能辅助工具")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("连接大语言模型与 CAD 软件的桥梁平台")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("支持多 CAD 软件生态的统一 AI 交互入口")] }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("1.2 产品愿景")] }),
      new Paragraph({
        spacing: { after: 200, line: 360 },
        children: [new TextRun({
          text: "让 CAD 设计回归创意本身，将繁琐的绘图操作交给 AI。通过自然语言交互，降低 CAD 软件使用门槛，提升设计效率，推动设计行业的智能化转型。",
          font: { eastAsia: "Microsoft YaHei" }
        })]
      }),

      // ==================== 产品亮点 ====================
      new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun("二、产品亮点")] }),
      new Paragraph({
        spacing: { after: 200, line: 360 },
        children: [new TextRun({
          text: "CAD_MCP 重新定义了人与 CAD 软件的交互方式，带来前所未有的设计体验革新。",
          font: { eastAsia: "Microsoft YaHei" }
        })]
      }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("2.1 六大核心亮点")] }),

      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        columnWidths: [2200, 6800],
        rows: [
          new TableRow({
            cantSplit: true,
            children: [
              new TableCell({
                borders,
                width: { size: 2200, type: WidthType.DXA },
                shading: { fill: "E3F2FD", type: ShadingType.CLEAR },
                margins: cellMargins,
                verticalAlign: "center",
                children: [new Paragraph({
                  alignment: AlignmentType.CENTER,
                  children: [new TextRun({ text: "💬 对话式操作", bold: true, color: "1565C0", font: { eastAsia: "Microsoft YaHei" } })]
                })]
              }),
              new TableCell({
                borders,
                width: { size: 6800, type: WidthType.DXA },
                margins: cellMargins,
                children: [new Paragraph({
                  children: [new TextRun({
                    text: "告别繁琐的菜单点击和命令行输入，用自然语言直接描述需求。\"画一个半径50的圆\"、\"把这条线向上移动20\"——想说就说，想画就画。",
                    font: { eastAsia: "Microsoft YaHei" }, size: 20
                  })]
                })]
              })
            ]
          }),
          new TableRow({
            cantSplit: true,
            children: [
              new TableCell({
                borders,
                width: { size: 2200, type: WidthType.DXA },
                shading: { fill: "E8F5E9", type: ShadingType.CLEAR },
                margins: cellMargins,
                verticalAlign: "center",
                children: [new Paragraph({
                  alignment: AlignmentType.CENTER,
                  children: [new TextRun({ text: "⚡ 效率倍增", bold: true, color: "2E7D32", font: { eastAsia: "Microsoft YaHei" } })]
                })]
              }),
              new TableCell({
                borders,
                width: { size: 6800, type: WidthType.DXA },
                margins: cellMargins,
                children: [new Paragraph({
                  children: [new TextRun({
                    text: "常用绘图操作效率提升 50% 以上，批量操作效率提升数倍。从多次点击到一句话指令，让设计师把时间花在创意上，而不是操作上。",
                    font: { eastAsia: "Microsoft YaHei" }, size: 20
                  })]
                })]
              })
            ]
          }),
          new TableRow({
            cantSplit: true,
            children: [
              new TableCell({
                borders,
                width: { size: 2200, type: WidthType.DXA },
                shading: { fill: "FFF3E0", type: ShadingType.CLEAR },
                margins: cellMargins,
                verticalAlign: "center",
                children: [new Paragraph({
                  alignment: AlignmentType.CENTER,
                  children: [new TextRun({ text: "🧠 智能理解", bold: true, color: "E65100", font: { eastAsia: "Microsoft YaHei" } })]
                })]
              }),
              new TableCell({
                borders,
                width: { size: 6800, type: WidthType.DXA },
                margins: cellMargins,
                children: [new Paragraph({
                  children: [new TextRun({
                    text: "基于大语言模型的深度理解能力，支持模糊指令、上下文记忆和多轮对话。AI 懂你的设计意图，即使描述不够精确，也能准确执行。",
                    font: { eastAsia: "Microsoft YaHei" }, size: 20
                  })]
                })]
              })
            ]
          }),
          new TableRow({
            cantSplit: true,
            children: [
              new TableCell({
                borders,
                width: { size: 2200, type: WidthType.DXA },
                shading: { fill: "F3E5F5", type: ShadingType.CLEAR },
                margins: cellMargins,
                verticalAlign: "center",
                children: [new Paragraph({
                  alignment: AlignmentType.CENTER,
                  children: [new TextRun({ text: "🔒 本地安全", bold: true, color: "7B1FA2", font: { eastAsia: "Microsoft YaHei" } })]
                })]
              }),
              new TableCell({
                borders,
                width: { size: 6800, type: WidthType.DXA },
                margins: cellMargins,
                children: [new Paragraph({
                  children: [new TextRun({
                    text: "所有数据本地处理，无需上传云端，保护设计知识产权。支持 Token 认证和导出白名单，确保企业级数据安全。",
                    font: { eastAsia: "Microsoft YaHei" }, size: 20
                  })]
                })]
              })
            ]
          }),
          new TableRow({
            cantSplit: true,
            children: [
              new TableCell({
                borders,
                width: { size: 2200, type: WidthType.DXA },
                shading: { fill: "E0F7FA", type: ShadingType.CLEAR },
                margins: cellMargins,
                verticalAlign: "center",
                children: [new Paragraph({
                  alignment: AlignmentType.CENTER,
                  children: [new TextRun({ text: "🔗 开放生态", bold: true, color: "00838F", font: { eastAsia: "Microsoft YaHei" } })]
                })]
              }),
              new TableCell({
                borders,
                width: { size: 6800, type: WidthType.DXA },
                margins: cellMargins,
                children: [new Paragraph({
                  children: [new TextRun({
                    text: "基于 MCP 标准协议，兼容各类大模型和 AI Agent。提供 REST API、OpenAI tools schema、Skills API，轻松融入现有工作流。",
                    font: { eastAsia: "Microsoft YaHei" }, size: 20
                  })]
                })]
              })
            ]
          }),
          new TableRow({
            cantSplit: true,
            children: [
              new TableCell({
                borders,
                width: { size: 2200, type: WidthType.DXA },
                shading: { fill: "FFEBEE", type: ShadingType.CLEAR },
                margins: cellMargins,
                verticalAlign: "center",
                children: [new Paragraph({
                  alignment: AlignmentType.CENTER,
                  children: [new TextRun({ text: "🎯 双平台支持", bold: true, color: "C62828", font: { eastAsia: "Microsoft YaHei" } })]
                })]
              }),
              new TableCell({
                borders,
                width: { size: 6800, type: WidthType.DXA },
                margins: cellMargins,
                children: [new Paragraph({
                  children: [new TextRun({
                    text: "同时支持 AutoCAD 和 FreeCAD 两大主流平台，一套技能，多平台复用。可扩展架构设计，未来将支持更多 CAD 软件。",
                    font: { eastAsia: "Microsoft YaHei" }, size: 20
                  })]
                })]
              })
            ]
          }),
        ]
      }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("2.2 Chat 交互的革命性优势")] }),
      new Paragraph({
        spacing: { after: 150, line: 360 },
        children: [new TextRun({
          text: "传统 CAD 软件的学习曲线陡峭，设计师需要记忆数百个命令和快捷键。CAD_MCP 将 Chat 对话引入 CAD 设计，彻底改变交互范式：",
          font: { eastAsia: "Microsoft YaHei" }
        })]
      }),

      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        columnWidths: [2500, 3250, 3250],
        rows: [
          new TableRow({
            cantSplit: true,
            children: [
              createHeaderCell("对比维度", 2500),
              createHeaderCell("传统 CAD 操作", 3250),
              createHeaderCell("CAD_MCP 对话式操作", 3250)
            ]
          }),
          new TableRow({ cantSplit: true, children: [
            createCell("学习成本", 2500, AlignmentType.CENTER),
            createCell("需学习数百个命令和快捷键，入门周期长", 3250),
            createCell("零门槛，会说话就会用 CAD", 3250)
          ]}),
          new TableRow({ cantSplit: true, children: [
            createCell("操作路径", 2500, AlignmentType.CENTER),
            createCell("多级菜单 / 命令行输入 / 快捷键组合", 3250),
            createCell("一句话描述需求，AI 自动执行", 3250)
          ]}),
          new TableRow({ cantSplit: true, children: [
            createCell("思维方式", 2500, AlignmentType.CENTER),
            createCell("人适应软件，按软件逻辑操作", 3250),
            createCell("软件适应人，按人的思维执行", 3250)
          ]}),
          new TableRow({ cantSplit: true, children: [
            createCell("复杂操作", 2500, AlignmentType.CENTER),
            createCell("需分步执行，步骤繁琐易出错", 3250),
            createCell("批量操作一次描述，AI 分步完成", 3250)
          ]}),
          new TableRow({ cantSplit: true, children: [
            createCell("错误恢复", 2500, AlignmentType.CENTER),
            createCell("手动 undo，需记住操作历史", 3250),
            createCell("对话式修正，\"撤销上一步\"即可", 3250)
          ]}),
          new TableRow({ cantSplit: true, children: [
            createCell("知识复用", 2500, AlignmentType.CENTER),
            createCell("依赖个人经验，难以传承", 3250),
            createCell("工作流模板化，最佳实践一键复用", 3250)
          ]}),
        ]
      }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("2.3 对工作效率的显著提升")] }),

      new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun("设计师工作流程重构")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [
          new TextRun({ text: "需求理解 → 自动绘图：", bold: true, font: { eastAsia: "Microsoft YaHei" } }),
          new TextRun("描述设计需求，AI 自动完成绘图，省去反复查找命令的时间")
        ]
      }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [
          new TextRun({ text: "批量修改 → 一句话搞定：", bold: true, font: { eastAsia: "Microsoft YaHei" } }),
          new TextRun("批量移动、复制、删除等操作，一次对话完成几十步操作")
        ]
      }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [
          new TextRun({ text: "信息查询 → 即时获取：", bold: true, font: { eastAsia: "Microsoft YaHei" } }),
          new TextRun("图纸信息、实体属性、尺寸测量，一问即得，无需手动测量")
        ]
      }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [
          new TextRun({ text: "设计迭代 → 快速响应：", bold: true, font: { eastAsia: "Microsoft YaHei" } }),
          new TextRun("方案修改不再需要重新绘制，对话式调整，快速响应变更")
        ]
      }),

      new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun("量化收益预期")] }),
      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        columnWidths: [3000, 2000, 4000],
        rows: [
          new TableRow({
            cantSplit: true,
            children: [
              createHeaderCell("指标", 3000),
              createHeaderCell("提升幅度", 2000),
              createHeaderCell("说明", 4000)
            ]
          }),
          new TableRow({ cantSplit: true, children: [
            createCell("常用绘图操作效率", 3000),
            createCell("+50% ~ +70%", 2000, AlignmentType.CENTER),
            createCell("从多次点击到一句话，操作步骤大幅减少", 4000)
          ]}),
          new TableRow({ cantSplit: true, children: [
            createCell("批量处理效率", 3000),
            createCell("+200% ~ +500%", 2000, AlignmentType.CENTER),
            createCell("批量绘制、批量编辑，一次指令完成数十次操作", 4000)
          ]}),
          new TableRow({ cantSplit: true, children: [
            createCell("新手上手时间", 3000),
            createCell("-70%", 2000, AlignmentType.CENTER),
            createCell("无需记忆命令，新人快速产出基础图纸", 4000)
          ]}),
          new TableRow({ cantSplit: true, children: [
            createCell("信息查询时间", 3000),
            createCell("-60%", 2000, AlignmentType.CENTER),
            createCell("图纸统计、尺寸测量、属性查询一键完成", 4000)
          ]}),
          new TableRow({ cantSplit: true, children: [
            createCell("重复工作占比", 3000),
            createCell("-80%", 2000, AlignmentType.CENTER),
            createCell("工作流模板化，重复性工作自动化完成", 4000)
          ]}),
        ]
      }),

      new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun("典型场景效率对比")] }),
      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        columnWidths: [2500, 2250, 2250, 2000],
        rows: [
          new TableRow({
            cantSplit: true,
            children: [
              createHeaderCell("工作场景", 2500),
              createHeaderCell("传统方式", 2250),
              createHeaderCell("CAD_MCP", 2250),
              createHeaderCell("效率提升", 2000)
            ]
          }),
          new TableRow({ cantSplit: true, children: [
            createCell("绘制 10 条直线", 2500),
            createCell("约 5 分钟", 2250, AlignmentType.CENTER),
            createCell("约 30 秒", 2250, AlignmentType.CENTER),
            createCell("90%↑", 2000, AlignmentType.CENTER)
          ]}),
          new TableRow({ cantSplit: true, children: [
            createCell("批量移动 50 个实体", 2500),
            createCell("约 10 分钟", 2250, AlignmentType.CENTER),
            createCell("约 1 分钟", 2250, AlignmentType.CENTER),
            createCell("90%↑", 2000, AlignmentType.CENTER)
          ]}),
          new TableRow({ cantSplit: true, children: [
            createCell("统计图纸实体数量", 2500),
            createCell("约 3 分钟", 2250, AlignmentType.CENTER),
            createCell("约 5 秒", 2250, AlignmentType.CENTER),
            createCell("97%↑", 2000, AlignmentType.CENTER)
          ]}),
          new TableRow({ cantSplit: true, children: [
            createCell("图层创建与设置", 2500),
            createCell("约 2 分钟", 2250, AlignmentType.CENTER),
            createCell("约 10 秒", 2250, AlignmentType.CENTER),
            createCell("92%↑", 2000, AlignmentType.CENTER)
          ]}),
          new TableRow({ cantSplit: true, children: [
            createCell("导出 PDF 图纸", 2500),
            createCell("约 3 分钟", 2250, AlignmentType.CENTER),
            createCell("约 15 秒", 2250, AlignmentType.CENTER),
            createCell("92%↑", 2000, AlignmentType.CENTER)
          ]}),
        ]
      }),

      // ==================== 分页 ====================
      new Paragraph({ children: [new PageBreak()] }),

      // ==================== 3. 核心架构 ====================
      new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun("三、核心架构")] }),
      new Paragraph({
        spacing: { after: 200, line: 360 },
        children: [new TextRun({
          text: "CAD_MCP 采用三层架构设计，确保系统的灵活性、可扩展性和稳定性：",
          font: { eastAsia: "Microsoft YaHei" }
        })]
      }),

      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        columnWidths: [2000, 3500, 3500],
        rows: [
          new TableRow({
            cantSplit: true,
            children: [
              createHeaderCell("层级", 2000),
              createHeaderCell("组件", 3500),
              createHeaderCell("功能说明", 3500)
            ]
          }),
          new TableRow({
            cantSplit: true,
            children: [
              createCell("表现层", 2000, AlignmentType.CENTER),
              createCell("Desktop Client (PySide6)", 3500),
              createCell("对话式 UI、LLM 工具调用、工作流执行器、状态管理", 3500)
            ]
          }),
          new TableRow({
            cantSplit: true,
            children: [
              createCell("服务层", 2000, AlignmentType.CENTER),
              createCell("MCP Server (FastAPI)", 3500),
              createCell("MCP JSON-RPC 工具服务、CAD Bridge、REST/OpenAI/Skills API", 3500)
            ]
          }),
          new TableRow({
            cantSplit: true,
            children: [
              createCell("执行层", 2000, AlignmentType.CENTER),
              createCell("CAD Plugin (.NET/Python)", 3500),
              createCell("CAD 进程内插件、本地 HTTP API、主线程 CAD 操作执行", 3500)
            ]
          }),
        ]
      }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("2.1 支持的 CAD 平台")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("AutoCAD：通过 .NET 插件集成，支持 AutoCAD 2014 及以上版本")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("FreeCAD：通过 Python Workbench 插件集成，开源免费")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("可扩展架构：支持快速接入更多 CAD 软件")] }),

      // ==================== 分页 ====================
      new Paragraph({ children: [new PageBreak()] }),

      // ==================== 3. 核心功能模块 ====================
      new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun("四、核心功能模块")] }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("4.1 CAD 绘图技能包")] }),
      new Paragraph({
        spacing: { after: 150, line: 360 },
        children: [new TextRun({
          text: "提供丰富的绘图工具，支持通过自然语言描述快速创建各类图形元素。",
          font: { eastAsia: "Microsoft YaHei" }
        })]
      }),
      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        columnWidths: [2800, 6200],
        rows: [
          new TableRow({
            cantSplit: true,
            children: [
              createHeaderCell("功能", 2800),
              createHeaderCell("说明", 6200)
            ]
          }),
          new TableRow({ cantSplit: true, children: [createCell("直线绘制", 2800), createCell("支持指定起点和终点坐标绘制直线", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("多段线绘制", 2800), createCell("支持复杂多段线，包含 bulge 圆弧段，可闭合", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("圆形绘制", 2800), createCell("指定圆心和半径绘制圆", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("矩形绘制", 2800), createCell("支持旋转角度的矩形绘制", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("圆弧绘制", 2800), createCell("指定圆心、半径、起止角度绘制圆弧", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("文本标注", 2800), createCell("添加文字标注，支持位置、高度、旋转设置", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("图层管理", 2800), createCell("创建图层、设置颜色和线型、切换当前图层", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("视图控制", 2800), createCell("缩放到全图、视图平移等", 6200)] }),
        ]
      }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("4.2 批量编辑与事务")] }),
      new Paragraph({
        spacing: { after: 150, line: 360 },
        children: [new TextRun({
          text: "支持批量操作和事务管理，确保复杂编辑的一致性和可撤销性。",
          font: { eastAsia: "Microsoft YaHei" }
        })]
      }),
      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        columnWidths: [2800, 6200],
        rows: [
          new TableRow({
            cantSplit: true,
            children: [
              createHeaderCell("功能", 2800),
              createHeaderCell("说明", 6200)
            ]
          }),
          new TableRow({ cantSplit: true, children: [createCell("批量操作", 2800), createCell("原子性批量绘制/编辑，支持事务回滚", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("实体移动", 2800), createCell("按 entity_id 移动实体，支持位移向量", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("实体旋转", 2800), createCell("绕指定基点旋转实体", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("实体复制", 2800), createCell("复制实体并位移", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("实体删除", 2800), createCell("删除指定实体", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("撤销/重做", 2800), createCell("支持 undo/redo 操作", 6200)] }),
        ]
      }),

      // ==================== 分页 ====================
      new Paragraph({ children: [new PageBreak()] }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("4.3 读图与测量")] }),
      new Paragraph({
        spacing: { after: 150, line: 360 },
        children: [new TextRun({
          text: "强大的图纸信息获取和测量能力，为 AI 决策提供数据支撑。",
          font: { eastAsia: "Microsoft YaHei" }
        })]
      }),
      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        columnWidths: [2800, 6200],
        rows: [
          new TableRow({
            cantSplit: true,
            children: [
              createHeaderCell("功能", 2800),
              createHeaderCell("说明", 6200)
            ]
          }),
          new TableRow({ cantSplit: true, children: [createCell("图纸信息", 2800), createCell("获取当前图纸的摘要信息和统计数据", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("实体列表", 2800), createCell("按图层、类型筛选列出实体", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("实体详情", 2800), createCell("获取单个实体的完整属性信息", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("窗口选择", 2800), createCell("通过矩形窗口选择实体", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("距离测量", 2800), createCell("测量两点间距离", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("长度测量", 2800), createCell("测量多段线总长度", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("面积测量", 2800), createCell("测量闭合区域面积", 6200)] }),
        ]
      }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("4.4 文档与导出")] }),
      new Paragraph({
        spacing: { after: 150, line: 360 },
        children: [new TextRun({
          text: "多文档管理和多种格式导出能力，满足不同工作流需求。",
          font: { eastAsia: "Microsoft YaHei" }
        })]
      }),
      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        columnWidths: [2800, 6200],
        rows: [
          new TableRow({
            cantSplit: true,
            children: [
              createHeaderCell("功能", 2800),
              createHeaderCell("说明", 6200)
            ]
          }),
          new TableRow({ cantSplit: true, children: [createCell("多文档管理", 2800), createCell("列出、激活多个打开的 CAD 文档", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("布局管理", 2800), createCell("模型空间/图纸空间布局切换", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("文档保存", 2800), createCell("保存和另存为 CAD 文件", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("PDF 导出", 2800), createCell("将当前布局导出为 PDF 文件", 6200)] }),
        ]
      }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("4.5 高级编辑功能")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("填充（HATCH）：支持 ANSI 等多种填充图案，可设置比例、角度、颜色")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("圆角/倒角：对直线进行圆角和倒角处理")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("块操作：块的创建、插入和管理（规划中）")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("标注功能：尺寸标注、公差标注（规划中）")] }),

      // ==================== 分页 ====================
      new Paragraph({ children: [new PageBreak()] }),

      // ==================== 4. 技术优势 ====================
      new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun("五、技术优势")] }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("5.1 标准化协议")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("基于 MCP（Model Context Protocol）标准协议，兼容性强")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("支持 JSON-RPC 2.0 over HTTP，易于集成和调试")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("提供 REST API、OpenAI tools schema、Skills API 多种集成方式")] }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("5.2 灵活的架构设计")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("三层解耦架构：UI / 服务 / CAD 插件独立演进")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("Bridge 模式：支持 mock 模式便于开发测试，http 模式连接真实 CAD")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("工具注册机制：可插拔的工具扩展体系")] }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("5.3 安全可靠")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("本地部署：所有数据在本地处理，无需上传云端")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("Token 认证：API 访问需认证，防止未授权访问")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("导出白名单：限制文件导出目录，防止数据泄露")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("日志脱敏：敏感信息自动脱敏处理")] }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("5.4 跨平台支持")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("桌面端：基于 PySide6，支持 Windows/macOS/Linux")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("多 LLM 支持：兼容 OpenAI 兼容接口的各类大模型")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("多 CAD 软件：AutoCAD、FreeCAD，可扩展更多")] }),

      // ==================== 5. 应用场景 ====================
      new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun("六、应用场景")] }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("6.1 建筑设计")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("快速绘制建筑平面图、立面图、剖面图")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("批量生成墙体、门窗、标注等建筑元素")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("图纸信息快速查询和统计")] }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("6.2 机械设计")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("快速绘制机械零件图和装配图")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("尺寸标注和公差标注自动化")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("标准件库智能调用")] }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("6.3 电气设计")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("电气原理图快速绘制")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("电气元件符号批量插入")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("线路统计和材料清单生成")] }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("6.4 教育与培训")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("CAD 教学辅助工具，降低学习门槛")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("交互式学习，即时反馈")] }),

      // ==================== 分页 ====================
      new Paragraph({ children: [new PageBreak()] }),

      // ==================== 6. 功能开发计划 ====================
      new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun("七、功能开发计划")] }),

      new Paragraph({
        spacing: { after: 200, line: 360 },
        children: [new TextRun({
          text: "CAD_MCP 产品采用迭代式开发策略，分为四个阶段逐步完善产品功能，持续提升用户体验。",
          font: { eastAsia: "Microsoft YaHei" }
        })]
      }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("7.1 V1.0 基础版（已完成）")] }),
      new Paragraph({
        spacing: { before: 100, after: 100 },
        children: [new TextRun({ text: "核心目标：", bold: true, font: { eastAsia: "Microsoft YaHei" } }), new TextRun(" 实现 CAD 基础绘图的对话式操作，验证技术可行性")]
      }),
      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        columnWidths: [2800, 6200],
        rows: [
          new TableRow({
            cantSplit: true,
            children: [
              createHeaderCell("功能模块", 2800),
              createHeaderCell("具体功能", 6200)
            ]
          }),
          new TableRow({ cantSplit: true, children: [createCell("基础绘图", 2800), createCell("直线、圆、矩形、圆弧、多段线绘制", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("图层管理", 2800), createCell("创建图层、设置颜色/线型、切换当前图层", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("基础编辑", 2800), createCell("移动、旋转、复制、删除实体", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("视图控制", 2800), createCell("缩放到全图", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("查询测量", 2800), createCell("图纸信息、实体列表、距离/面积测量", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("文档管理", 2800), createCell("多文档切换、布局切换、保存、PDF 导出", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("批量操作", 2800), createCell("批量绘图/编辑、undo/redo 事务支持", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("桌面客户端", 2800), createCell("PySide6 对话 UI、LLM 集成、MCP 客户端", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("CAD 支持", 2800), createCell("AutoCAD 插件 + FreeCAD Workbench", 6200)] }),
        ]
      }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("7.2 V1.5 增强版（计划中，预计 3 个月）")] }),
      new Paragraph({
        spacing: { before: 100, after: 100 },
        children: [new TextRun({ text: "核心目标：", bold: true, font: { eastAsia: "Microsoft YaHei" } }), new TextRun(" 丰富高级绘图功能，强化智能理解能力")]
      }),
      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        columnWidths: [2800, 6200],
        rows: [
          new TableRow({
            cantSplit: true,
            children: [
              createHeaderCell("功能模块", 2800),
              createHeaderCell("具体功能", 6200)
            ]
          }),
          new TableRow({ cantSplit: true, children: [createCell("高级绘图", 2800), createCell("椭圆、样条曲线、多边形、射线、构造线", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("标注功能", 2800), createCell("线性标注、对齐标注、半径标注、直径标注、角度标注", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("文字增强", 2800), createCell("多行文字、文字样式管理、字段", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("块功能", 2800), createCell("创建块、插入块、块属性、块编辑器", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("填充增强", 2800), createCell("渐变填充、自定义图案、边界编辑", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("阵列功能", 2800), createCell("矩形阵列、环形阵列、路径阵列", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("智能理解", 2800), createCell("自然语言参数解析、模糊指令理解、上下文记忆", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("工作流模板", 2800), createCell("常用设计工作流模板库，一键复用", 6200)] }),
        ]
      }),

      // ==================== 分页 ====================
      new Paragraph({ children: [new PageBreak()] }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("7.3 V2.0 专业版（规划中，预计 6 个月）")] }),
      new Paragraph({
        spacing: { before: 100, after: 100 },
        children: [new TextRun({ text: "核心目标：", bold: true, font: { eastAsia: "Microsoft YaHei" } }), new TextRun(" 深度行业定制，支持复杂设计场景")]
      }),
      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        columnWidths: [2800, 6200],
        rows: [
          new TableRow({
            cantSplit: true,
            children: [
              createHeaderCell("功能模块", 2800),
              createHeaderCell("具体功能", 6200)
            ]
          }),
          new TableRow({ cantSplit: true, children: [createCell("参数化设计", 2800), createCell("参数化绘图、约束求解、变量化设计", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("行业库", 2800), createCell("建筑/机械/电气专业图块库、标准件库", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("智能识图", 2800), createCell("图纸语义理解、自动分类、设计意图识别", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("设计检查", 2800), createCell("规范检查、错误检测、设计建议", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("BOM 生成", 2800), createCell("材料清单自动生成、统计分析、导出 Excel", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("批量出图", 2800), createCell("批量图纸生成、批量打印、批量导出", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("外部参照", 2800), createCell("XRef 管理、底图附着、参照编辑", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("协作功能", 2800), createCell("图纸对比、版本管理、设计评审", 6200)] }),
        ]
      }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("7.4 V3.0 智能版（展望，预计 12 个月）")] }),
      new Paragraph({
        spacing: { before: 100, after: 100 },
        children: [new TextRun({ text: "核心目标：", bold: true, font: { eastAsia: "Microsoft YaHei" } }), new TextRun(" AI 深度赋能设计全流程，实现自主设计能力")]
      }),
      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        columnWidths: [2800, 6200],
        rows: [
          new TableRow({
            cantSplit: true,
            children: [
              createHeaderCell("功能模块", 2800),
              createHeaderCell("具体功能", 6200)
            ]
          }),
          new TableRow({ cantSplit: true, children: [createCell("AI 设计生成", 2800), createCell("根据需求描述自动生成设计方案、多方案比选", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("智能优化", 2800), createCell("设计方案自动优化、成本优化、性能优化", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("知识图谱", 2800), createCell("设计知识图谱、规范知识库、最佳实践库", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("多模态交互", 2800), createCell("语音交互、手绘识别、照片转 CAD", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("3D 支持", 2800), createCell("3D 建模支持、实体编辑、渲染", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("插件市场", 2800), createCell("第三方插件生态、行业解决方案市场", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("云端协同", 2800), createCell("云端协作、多人实时编辑、项目管理", 6200)] }),
          new TableRow({ cantSplit: true, children: [createCell("API 开放平台", 2800), createCell("开放 API、Webhook、企业集成方案", 6200)] }),
        ]
      }),

      // ==================== 分页 ====================
      new Paragraph({ children: [new PageBreak()] }),

      // ==================== 7.5 技术路线图 ====================
      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("7.5 技术路线图")] }),
      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        columnWidths: [1800, 2400, 4800],
        rows: [
          new TableRow({
            cantSplit: true,
            children: [
              createHeaderCell("时间", 1800),
              createHeaderCell("版本", 2400),
              createHeaderCell("技术重点", 4800)
            ]
          }),
          new TableRow({ cantSplit: true, children: [
            createCell("已完成", 1800, AlignmentType.CENTER),
            createCell("V1.0 基础版", 2400),
            createCell("MCP 协议实现、基础工具链、AutoCAD/FreeCAD 双平台支持", 4800)
          ]}),
          new TableRow({ cantSplit: true, children: [
            createCell("+3 个月", 1800, AlignmentType.CENTER),
            createCell("V1.5 增强版", 2400),
            createCell("高级绘图工具、标注系统、块功能、工作流模板引擎", 4800)
          ]}),
          new TableRow({ cantSplit: true, children: [
            createCell("+6 个月", 1800, AlignmentType.CENTER),
            createCell("V2.0 专业版", 2400),
            createCell("参数化引擎、行业知识库、智能识图、批量处理", 4800)
          ]}),
          new TableRow({ cantSplit: true, children: [
            createCell("+12 个月", 1800, AlignmentType.CENTER),
            createCell("V3.0 智能版", 2400),
            createCell("AI 设计生成、多模态交互、云端协同、开放平台", 4800)
          ]}),
        ]
      }),

      // ==================== 7. 产品价值 ====================
      new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun("八、产品价值")] }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("8.1 效率提升")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("操作效率提升 50%+：常用绘图操作从多次点击变为一句话指令")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("学习成本降低 70%：无需记忆复杂命令和快捷键")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("批量操作效率提升数倍：批量绘图、批量修改一键完成")] }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("8.2 质量保障")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("减少人为操作失误：AI 精确执行参数化指令")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("设计规范检查：自动检查设计是否符合规范要求")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("可追溯的操作历史：所有操作可记录、可撤销、可审计")] }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("8.3 商业价值")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("缩短项目周期：设计效率提升直接缩短项目交付时间")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("降低人力成本：初级设计师也能完成复杂操作")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("知识沉淀：设计经验和最佳实践沉淀为可复用的工作流")] }),

      new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun("8.4 战略价值")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("抢占 AI+CAD 赛道先机：布局设计智能化未来")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("构建技术壁垒：MCP 生态 + 行业知识库 + AI 模型")] }),
      new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 100 },
        children: [new TextRun("平台化发展：从工具到平台，构建行业生态")] }),

      // ==================== 结尾 ====================
      new Paragraph({ spacing: { before: 600 } }),
      new Paragraph({
        alignment: AlignmentType.CENTER,
        spacing: { after: 200 },
        children: [new TextRun({
          text: "CAD_MCP — 让 AI 成为您的智能设计助手",
          bold: true,
          size: 28,
          color: "1565C0",
          font: { ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft YaHei" }
        })]
      }),
      new Paragraph({
        alignment: AlignmentType.CENTER,
        children: [new TextRun({
          text: "用自然语言对话，释放 CAD 设计生产力",
          size: 22,
          color: "616161",
          font: { ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft YaHei" }
        })]
      }),
    ]
  }]
});

Packer.toBuffer(doc).then(buffer => {
  fs.writeFileSync("CAD_MCP_产品宣传书.docx", buffer);
  console.log("产品宣传书生成成功：CAD_MCP_产品宣传书.docx");
});
