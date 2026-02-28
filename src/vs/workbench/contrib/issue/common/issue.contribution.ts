/*---------------------------------------------------------------------------------------------
 *  Copyright (c) Microsoft Corporation. All rights reserved.
 *  Licensed under the MIT License. See License.txt in the project root for license information.
 *--------------------------------------------------------------------------------------------*/

import { Disposable } from '../../../../base/common/lifecycle.js';
import { URI } from '../../../../base/common/uri.js';
import { localize2 } from '../../../../nls.js';
import { Categories } from '../../../../platform/action/common/actionCommonCategories.js';
import { MenuId, MenuRegistry } from '../../../../platform/actions/common/actions.js';
import { CommandsRegistry } from '../../../../platform/commands/common/commands.js';
import { IOpenerService } from '../../../../platform/opener/common/opener.js';
import { InstantiationType, registerSingleton } from '../../../../platform/instantiation/common/extensions.js';
import { IProductService } from '../../../../platform/product/common/productService.js';
import { IWorkbenchContribution } from '../../../common/contributions.js';
import { IWorkbenchIssueService, IssueReporterData } from './issue.js';

const OpenIssueReporterActionId = 'workbench.action.openIssueReporter';
const OpenIssueReporterApiId = 'vscode.openIssueReporter';

class WorkbenchIssueService implements IWorkbenchIssueService {
	declare readonly _serviceBrand: undefined;

	constructor(
		@IProductService private readonly productService: IProductService,
		@IOpenerService private readonly openerService: IOpenerService,
	) { }

	async openReporter(_dataOverrides?: Partial<IssueReporterData>): Promise<void> {
		if (!this.productService.reportIssueUrl) {
			return;
		}

		await this.openerService.open(URI.parse(this.productService.reportIssueUrl));
	}
}

registerSingleton(IWorkbenchIssueService, WorkbenchIssueService, InstantiationType.Delayed);

export class BaseIssueContribution extends Disposable implements IWorkbenchContribution {
	constructor() {
		super();

		this._register(CommandsRegistry.registerCommand(OpenIssueReporterActionId, accessor => accessor.get(IWorkbenchIssueService).openReporter()));
		this._register(CommandsRegistry.registerCommand(OpenIssueReporterApiId, accessor => accessor.get(IWorkbenchIssueService).openReporter()));

		MenuRegistry.appendMenuItem(MenuId.CommandPalette, {
			command: {
				id: OpenIssueReporterActionId,
				title: localize2({ key: 'reportIssueInEnglish', comment: ['Translate this to "Report Issue in English" in all languages please!'] }, "Report Issue..."),
				category: Categories.Help
			}
		});
	}
}

new BaseIssueContribution();
