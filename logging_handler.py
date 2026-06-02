#!/usr/bin/env python3

"""
VolanX™ Logging Handler Module
Developed by Wavervanir International LLC
=====================================================
Thread-safe logging handler for GUI applications
"""

import logging
import queue


class QueueHandler(logging.Handler):
    """
    A custom logging handler that sends records to a queue.
    This is used to pass log messages from worker threads to the main GUI thread
    in a thread-safe manner.
    """

    def __init__(self, log_queue: queue.Queue):
        """
        Initialize the handler with a queue.

        Args:
            log_queue: A queue.Queue object to receive log records
        """
        super().__init__()
        self.log_queue = log_queue

    def emit(self, record):
        """
        Puts the formatted log record into the queue.

        Args:
            record: A LogRecord instance containing the log information
        """
        try:
            # Format the record and put it in the queue
            msg = self.format(record)
            self.log_queue.put(msg)
        except Exception:
            # If there's an error putting the message in the queue,
            # we don't want to raise an exception as it could break the application
            self.handleError(record)

    def close(self):
        """
        Clean up the handler.
        """
        super().close()